"""Collects what the website shows: the final results and what each step added."""

from collections.abc import Sequence, Set
from statistics import mean

from pydantic import BaseModel

from firstfault.report.statistics import Interval, confidence_interval
from firstfault.report.summary import (
    BASELINE,
    FIRSTFAULT,
    VERSIONS,
    AgentSummary,
    Standing,
    incident_scores,
    standings,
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
    names: int
    confirmed_names: int
    agents: list[AgentSummary]
    incidents_with_rule: int
    standings: list[Standing]
    # The same, with every name counted as wrong that the double-check doesn't confirm.
    strict_standings: list[Standing]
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
        names=agreement[1],
        confirmed_names=agreement[0],
        agents=[summarise(final, agent) for agent in (BASELINE, FIRSTFAULT)],
        incidents_with_rule=len(ours.keys() & with_rule),
        standings=standings(final, with_rule),
        strict_standings=standings(only_confirmed, with_rule),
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
