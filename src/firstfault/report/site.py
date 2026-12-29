"""Collects what the website shows about the final test."""

from collections.abc import Sequence
from statistics import mean

from pydantic import BaseModel

from firstfault.report.statistics import Interval, confidence_interval, paired_difference
from firstfault.report.summary import (
    BASELINE,
    BASELINE_WITH_RULE,
    FIRSTFAULT,
    ONE_CONVERSATION,
    VERSION_2,
    Share,
    incident_scores,
    shares,
)
from firstfault.runs import RunRecord


class AgentScore(BaseModel):
    agent: str
    score: Interval


class IncidentResult(BaseModel):
    incident: str
    baseline: float
    baseline_with_rule: float
    firstfault: float


class Lead(BaseModel):
    """How far FirstFault is ahead of the standard agent, and what brings it there."""

    points: Interval
    shares: list[Share]


class SiteResults(BaseModel):
    agents: list[AgentScore]
    lead: Lead
    # The same, with every name counted as wrong that the double-check doesn't confirm.
    strict_lead: Lead
    names: int
    confirmed_names: int
    incidents: list[IncidentResult]
    # On the same incidents, played after their answers were known.
    version_2: float


def site_results(
    final: Sequence[RunRecord],
    played_again: Sequence[RunRecord],
    only_confirmed: Sequence[RunRecord],
    agreement: tuple[int, int],
) -> SiteResults:
    agents = (BASELINE, BASELINE_WITH_RULE, ONE_CONVERSATION, FIRSTFAULT)
    scores = {agent: incident_scores(final, agent) for agent in agents}
    return SiteResults(
        agents=[
            AgentScore(agent=agent, score=confidence_interval(own)) for agent, own in scores.items()
        ],
        lead=_lead(final),
        strict_lead=_lead(only_confirmed),
        names=agreement[1],
        confirmed_names=agreement[0],
        incidents=[
            IncidentResult(
                incident=name,
                baseline=scores[BASELINE][name],
                baseline_with_rule=scores[BASELINE_WITH_RULE][name],
                firstfault=scores[FIRSTFAULT][name],
            )
            for name in scores[BASELINE]
        ],
        version_2=mean(incident_scores(played_again, VERSION_2).values()),
    )


def _lead(runs: Sequence[RunRecord]) -> Lead:
    ours, theirs = incident_scores(runs, FIRSTFAULT), incident_scores(runs, BASELINE)
    return Lead(points=paired_difference(ours, theirs), shares=shares(runs))
