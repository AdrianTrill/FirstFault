"""Compares both tools: how often each answer has everything that the case's makers expect."""

from collections.abc import Collection, Mapping, Sequence
from statistics import mean

from pydantic import BaseModel

from firstfault.holmes.cases import Selection
from firstfault.holmes.judge import JudgedRun
from firstfault.report.statistics import Interval, confidence_interval, paired_difference

FIRSTFAULT, HOLMESGPT = "firstfault", "holmesgpt"
LABELS = {FIRSTFAULT: "FirstFault 0.1.0", HOLMESGPT: "HolmesGPT 0.50.0"}


class Standing(BaseModel, frozen=True):
    tool: str
    label: str
    passed: Interval
    # Cases that it solved in every run, and in none.
    always: int
    never: int
    seconds: float
    calls: float
    input_tokens: float
    output_tokens: float
    public_cost_usd: float


class Comparison(BaseModel, frozen=True):
    """Both tools on some of the cases, and how far FirstFault is ahead, paired by case."""

    label: str
    cases: int
    firstfault: float
    holmesgpt: float
    lead: Interval


def by_case(runs: Sequence[JudgedRun], tool: str) -> dict[str, float]:
    """The share of a tool's runs that passed, for every case."""
    found: dict[str, list[float]] = {}
    for run in runs:
        if run.agent == tool and run.score:
            found.setdefault(run.incident, []).append(run.score.value)
    return {case: mean(values) for case, values in found.items()}


def standing(runs: Sequence[JudgedRun], tool: str) -> Standing:
    own = [run for run in runs if run.agent == tool]
    scores = by_case(own, tool)
    return Standing(
        tool=tool,
        label=LABELS[tool],
        passed=confidence_interval(scores),
        always=sum(score == 1 for score in scores.values()),
        never=sum(score == 0 for score in scores.values()),
        seconds=mean(run.seconds for run in own),
        calls=mean(run.turns for run in own),
        input_tokens=mean(run.input_tokens for run in own),
        output_tokens=mean(run.output_tokens for run in own),
        public_cost_usd=mean(run.public_cost_usd for run in own),
    )


def compare(runs: Sequence[JudgedRun], selection: Selection) -> list[Comparison]:
    """The first comparison is the result. The other two split it."""
    ours, theirs = by_case(runs, FIRSTFAULT), by_case(runs, HOLMESGPT)
    wording = selection.graded_for_wording
    groups = [
        ("All cases", ours.keys()),
        ("Only the cause is graded", ours.keys() - wording),
        ("The wording is graded too", ours.keys() & wording),
    ]
    return [_compare(label, ours, theirs, group) for label, group in groups if group]


def _compare(
    label: str, ours: Mapping[str, float], theirs: Mapping[str, float], group: Collection[str]
) -> Comparison:
    # Sorted, so that the resampling gives the same interval every time.
    our_part = {case: ours[case] for case in sorted(group)}
    their_part = {case: theirs[case] for case in sorted(group)}
    return Comparison(
        label=label,
        cases=len(group),
        firstfault=mean(our_part.values()),
        holmesgpt=mean(their_part.values()),
        lead=paired_difference(our_part, their_part),
    )


def to_markdown(runs: Sequence[JudgedRun], selection: Selection) -> str:
    standings = [standing(runs, tool) for tool in LABELS]
    ours, theirs = by_case(runs, FIRSTFAULT), by_case(runs, HOLMESGPT)
    parts = [
        _table(
            ["Tool", "Passed (95% interval)", "Always", "Never", "Seconds", "Calls", "Cost"],
            [
                [
                    found.label,
                    str(found.passed),
                    str(found.always),
                    str(found.never),
                    f"{found.seconds:.0f}",
                    f"{found.calls:.0f}",
                    f"${found.public_cost_usd:.3f}",
                ]
                for found in standings
            ],
        ),
        _table(
            ["Cases", "Number", "FirstFault", "HolmesGPT", "FirstFault's lead"],
            [
                [
                    found.label,
                    str(found.cases),
                    f"{found.firstfault:.1%}",
                    f"{found.holmesgpt:.1%}",
                    found.lead.in_points(),
                ]
                for found in compare(runs, selection)
            ],
        ),
        _table(
            ["Case", "FirstFault", "HolmesGPT"],
            [
                [case, f"{ours[case]:.0%}", f"{theirs[case]:.0%}"]
                for case in selection.chosen
                if case in ours
            ],
        ),
    ]
    return "\n".join(parts)


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "".join(f"| {' | '.join(cells)} |\n" for cells in lines)
