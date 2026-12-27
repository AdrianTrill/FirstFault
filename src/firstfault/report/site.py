"""Collects what the website shows: the final results and what each step added."""

from collections.abc import Sequence, Set
from statistics import mean

from pydantic import BaseModel

from firstfault.report.statistics import Interval, confidence_interval, paired_difference
from firstfault.report.summary import (
    BASELINE,
    FIRSTFAULT,
    VERSIONS,
    AgentSummary,
    GroupResult,
    group_results,
    incident_scores,
    summarise,
)
from firstfault.runs import RunRecord


class IncidentResult(BaseModel):
    incident: str
    baseline: float
    firstfault: float


class StepResult(BaseModel):
    label: str
    score: float


class SiteResults(BaseModel):
    baseline: Interval
    firstfault: Interval
    difference: Interval
    names: int
    confirmed_names: int
    # With every unconfirmed name counted as wrong: overall, and where the rule doesn't apply.
    worst_case: Interval
    worst_case_others: Interval
    agents: list[AgentSummary]
    groups: list[GroupResult]
    incidents: list[IncidentResult]
    steps: list[StepResult]


def site_results(
    final: Sequence[RunRecord],
    development: Sequence[RunRecord],
    with_rule: Set[str],
    only_confirmed: Sequence[RunRecord],
    agreement: tuple[int, int],
) -> SiteResults:
    theirs, ours = incident_scores(final, BASELINE), incident_scores(final, FIRSTFAULT)
    return SiteResults(
        baseline=confidence_interval(theirs),
        firstfault=confidence_interval(ours),
        difference=paired_difference(ours, theirs),
        names=agreement[1],
        confirmed_names=agreement[0],
        worst_case=paired_difference(
            incident_scores(only_confirmed, FIRSTFAULT), incident_scores(only_confirmed, BASELINE)
        ),
        worst_case_others=group_results(only_confirmed, with_rule)[-1].difference,
        agents=[summarise(final, agent) for agent in (BASELINE, FIRSTFAULT)],
        groups=group_results(final, with_rule),
        incidents=[
            IncidentResult(incident=name, baseline=theirs[name], firstfault=ours[name])
            for name in theirs
        ],
        steps=[
            StepResult(label=label, score=mean(scores.values()))
            for label, agent, step in VERSIONS
            if (scores := incident_scores(development, agent, step))
        ],
    )
