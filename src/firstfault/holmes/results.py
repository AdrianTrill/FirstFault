"""Compares the tools: how often an answer has everything that the case's makers expect."""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from firstfault.holmes.cases import Selection
from firstfault.holmes.judge import JudgedRun
from firstfault.report.match import (
    Comparison,
    Standing,
    by_case,
    compare,
    comparison_table,
    standing,
    standings_table,
    table,
)
from firstfault.report.statistics import Interval

FIRSTFAULT, HOLMESGPT, SUCCESSOR = "firstfault", "holmesgpt", "firstfault-next"
LABELS = {
    FIRSTFAULT: "FirstFault 0.1.0",
    HOLMESGPT: "HolmesGPT 0.50.0",
    SUCCESSOR: "FirstFault 0.2.0rc1, made after seeing these cases",
}


def label_of(tool: str) -> str:
    """Later versions are called after their number, such as firstfault-0.2.0."""
    number = tool.removeprefix("firstfault-")
    return LABELS.get(tool, f"FirstFault {number}, made after seeing these cases")


def tools_in(runs: Sequence[JudgedRun]) -> list[str]:
    """The players of the match first, and later versions after them."""
    played = {run.agent for run in runs}
    return [*(tool for tool in LABELS if tool in played), *sorted(played - LABELS.keys())]


class CaseScores(BaseModel, frozen=True):
    """How often each tool passed one case."""

    case: str
    question: str
    passed: dict[str, float]


class SiteMatch(BaseModel, frozen=True):
    """What the website shows: both tools, and the latest version of FirstFault."""

    standings: list[Standing]
    lead: Interval
    cases: list[CaseScores]


def _standing(runs: Sequence[JudgedRun], tool: str) -> Standing:
    return standing(runs, tool, label_of(tool))


def compare_groups(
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
    return [compare(label, ours, theirs, group) for label, group in groups if group]


def site_match(
    runs: Sequence[JudgedRun], selection: Selection, questions: Mapping[str, str]
) -> SiteMatch:
    *_, latest = tools_in(runs)
    shown = [FIRSTFAULT, HOLMESGPT, latest]
    scores = {tool: by_case(runs, tool) for tool in shown}
    return SiteMatch(
        standings=[_standing(runs, tool) for tool in shown],
        lead=compare_groups(runs, selection)[0].lead,
        cases=[
            CaseScores(
                case=case,
                question=questions[case],
                passed={tool: scores[tool][case] for tool in shown},
            )
            for case in selection.chosen
            if all(case in scores[tool] for tool in shown)
        ],
    )


def to_markdown(runs: Sequence[JudgedRun], selection: Selection) -> str:
    played = tools_in(runs)
    scores = {tool: by_case(runs, tool) for tool in played}
    parts = [
        standings_table([_standing(runs, tool) for tool in played]),
        *(
            comparison_table(
                label_of(tool), label_of(HOLMESGPT), compare_groups(runs, selection, tool)
            )
            for tool in played
            if tool != HOLMESGPT
        ),
        table(
            ["Case", *(label_of(tool) for tool in played)],
            [
                [case, *(f"{scores[tool][case]:.0%}" for tool in played)]
                for case in selection.chosen
                if all(case in scores[tool] for tool in played)
            ],
        ),
    ]
    return "\n".join(parts)
