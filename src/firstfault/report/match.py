"""Compares tools that played the same cases several times each."""

from collections.abc import Collection, Mapping, Sequence
from statistics import mean

from pydantic import BaseModel

from firstfault.report.statistics import Interval, confidence_interval, paired_difference
from firstfault.runs import RunRecord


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


def tools_in(runs: Sequence[RunRecord], players: Collection[str]) -> list[str]:
    """The players of the match first, and later versions of FirstFault after them."""
    played = {run.agent for run in runs}
    return [*(tool for tool in players if tool in played), *sorted(played - {*players})]


def by_case(runs: Sequence[RunRecord], tool: str) -> dict[str, float]:
    """The share of a tool's runs that passed, for every case."""
    found: dict[str, list[float]] = {}
    for run in runs:
        if run.agent == tool and run.score:
            found.setdefault(run.incident, []).append(run.score.value)
    return {case: mean(values) for case, values in found.items()}


def standing(runs: Sequence[RunRecord], tool: str, label: str) -> Standing:
    own = [run for run in runs if run.agent == tool]
    scores = by_case(own, tool)
    return Standing(
        tool=tool,
        label=label,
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


def standings_table(standings: Sequence[Standing]) -> str:
    return table(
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
    )


def comparison_table(ours: str, theirs: str, comparisons: Sequence[Comparison]) -> str:
    return table(
        ["Cases", "Number", ours, theirs, "FirstFault's lead"],
        [
            [
                found.label,
                str(found.cases),
                f"{found.firstfault:.1%}",
                f"{found.holmesgpt:.1%}",
                found.lead.in_points(),
            ]
            for found in comparisons
        ],
    )


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "".join(f"| {' | '.join(cells)} |\n" for cells in lines)
