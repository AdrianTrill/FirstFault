"""Compares the tools: how often an answer has everything that the case's makers expect."""

from collections.abc import Collection, Mapping, Sequence
from statistics import mean

from pydantic import BaseModel

from firstfault.holmes.cases import Selection
from firstfault.holmes.judge import JudgedRun
from firstfault.report.statistics import Interval, confidence_interval, paired_difference

FIRSTFAULT, HOLMESGPT, SUCCESSOR = "firstfault", "holmesgpt", "firstfault-next"
LABELS = {
    FIRSTFAULT: "FirstFault 0.1.0",
    HOLMESGPT: "HolmesGPT 0.50.0",
    SUCCESSOR: "FirstFault 0.2.0rc1, made after seeing these cases",
}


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
    """FirstFault and HolmesGPT on some of the cases, and FirstFault's lead, paired by case."""

    label: str
    cases: int
    firstfault: float
    holmesgpt: float
    lead: Interval


class CaseScores(BaseModel, frozen=True):
    """How often each tool passed one case."""

    case: str
    question: str
    passed: dict[str, float]


class SiteMatch(BaseModel, frozen=True):
    """What the website shows."""

    standings: list[Standing]
    lead: Interval
    cases: list[CaseScores]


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


def compare(
    runs: Sequence[JudgedRun], selection: Selection, version: str = FIRSTFAULT
) -> list[Comparison]:
    """The first comparison is the result. The other two split it."""
    ours, theirs = by_case(runs, version), by_case(runs, HOLMESGPT)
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


def site_match(
    runs: Sequence[JudgedRun], selection: Selection, questions: Mapping[str, str]
) -> SiteMatch:
    played = [tool for tool in LABELS if by_case(runs, tool)]
    scores = {tool: by_case(runs, tool) for tool in played}
    return SiteMatch(
        standings=[standing(runs, tool) for tool in played],
        lead=compare(runs, selection)[0].lead,
        cases=[
            CaseScores(
                case=case,
                question=questions[case],
                passed={tool: scores[tool][case] for tool in played},
            )
            for case in selection.chosen
            if all(case in scores[tool] for tool in played)
        ],
    )


def to_markdown(runs: Sequence[JudgedRun], selection: Selection) -> str:
    played = [tool for tool in LABELS if by_case(runs, tool)]
    scores = {tool: by_case(runs, tool) for tool in played}
    parts = [
        _table(
            ["Tool", "Passed (95% interval)", "Always", "Never", "Seconds", "Calls", "Cost"],
            [_describe(standing(runs, tool)) for tool in played],
        ),
        *(
            _table(
                ["Cases", "Number", LABELS[tool], LABELS[HOLMESGPT], "FirstFault's lead"],
                [_weigh(found) for found in compare(runs, selection, tool)],
            )
            for tool in played
            if tool != HOLMESGPT
        ),
        _table(
            ["Case", *(LABELS[tool] for tool in played)],
            [
                [case, *(f"{scores[tool][case]:.0%}" for tool in played)]
                for case in selection.chosen
                if all(case in scores[tool] for tool in played)
            ],
        ),
    ]
    return "\n".join(parts)


def _describe(found: Standing) -> list[str]:
    return [
        found.label,
        str(found.passed),
        str(found.always),
        str(found.never),
        f"{found.seconds:.0f}",
        f"{found.calls:.0f}",
        f"${found.public_cost_usd:.3f}",
    ]


def _weigh(found: Comparison) -> list[str]:
    return [
        found.label,
        str(found.cases),
        f"{found.firstfault:.1%}",
        f"{found.holmesgpt:.1%}",
        found.lead.in_points(),
    ]


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "".join(f"| {' | '.join(cells)} |\n" for cells in lines)
