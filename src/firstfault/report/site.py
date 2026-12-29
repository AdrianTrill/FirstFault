"""Collects what the website shows about the final test."""

from collections.abc import Sequence, Set
from statistics import mean

from pydantic import BaseModel

from firstfault.report.summary import (
    BASELINE,
    FIRSTFAULT,
    VERSION_2,
    Share,
    Standing,
    incident_scores,
    shares,
    standings,
)
from firstfault.runs import RunRecord


class IncidentResult(BaseModel):
    incident: str
    baseline: float
    firstfault: float


class SiteResults(BaseModel):
    names: int
    confirmed_names: int
    incidents_with_rule: int
    standings: list[Standing]
    shares: list[Share]
    # The same, with every name counted as wrong that the double-check doesn't confirm.
    strict_standings: list[Standing]
    incidents: list[IncidentResult]
    # On the same incidents, played after their answers were known.
    version_2: float


def site_results(
    final: Sequence[RunRecord],
    played_again: Sequence[RunRecord],
    with_rule: Set[str],
    only_confirmed: Sequence[RunRecord],
    agreement: tuple[int, int],
) -> SiteResults:
    theirs, ours = incident_scores(final, BASELINE), incident_scores(final, FIRSTFAULT)
    return SiteResults(
        names=agreement[1],
        confirmed_names=agreement[0],
        incidents_with_rule=len(ours.keys() & with_rule),
        standings=standings(final, with_rule),
        shares=shares(final),
        strict_standings=standings(only_confirmed, with_rule),
        incidents=[
            IncidentResult(incident=name, baseline=theirs[name], firstfault=ours[name])
            for name in theirs
        ],
        version_2=mean(incident_scores(played_again, VERSION_2).values()),
    )
