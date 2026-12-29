"""Scores runs as RCAEval does: at which place does an agent name the faulty service?"""

from collections.abc import Callable, Mapping, Sequence
from statistics import mean
from typing import Any

from pydantic import BaseModel, ValidationError

from firstfault.rcaeval.cases import CaseFolder
from firstfault.report.statistics import Interval, confidence_interval, paired_difference
from firstfault.runs import RunRecord, RunStore
from firstfault.settings import REPOSITORY

# One run per case in the final test, because more cases tell more than repeats of the same ones.
RESULTS = {
    name: RunStore(REPOSITORY / "results" / "rcaeval" / name, repeats=repeats)
    for name, repeats in (("development", 2), ("final", 1))
}
FIRSTFAULT = "firstfault"
LABELS = {
    "baro": "BARO, no language model",
    "growth": "One rule, no language model",
    "standard": "ITBench's standard agent",
    "reference": "RCAEval's reference agent",
    FIRSTFAULT: "FirstFault 2",
}
DEEPEST = 5


class Standing(BaseModel, frozen=True):
    """How well an agent did. RCAEval calls the first number AC@1 and the second Avg@5."""

    agent: str
    label: str
    cases: int
    first_right: Interval
    among_first: float
    by_set: dict[str, float]
    turns: float
    minutes: float
    public_cost_usd: float
    # How far FirstFault is ahead of it, paired by case.
    lead: Interval | None
    lead_among_first: Interval | None


class Ranking(BaseModel):
    ranks: list[str]


def place(answer: str | None, service: str) -> int | None:
    """Find the faulty service in a ranking of services and metrics, counting each service once."""
    try:
        ranks = Ranking.model_validate_json(answer or "").ranks
    except ValidationError:
        return None
    services = list(dict.fromkeys(map(_to_service, ranks)))
    return services.index(service) + 1 if service in services else None


def _to_service(candidate: str) -> str:
    """Do as RCAEval's scorer: a metric counts for its service, a database for its owner."""
    return candidate.strip().lower().split("_")[0].replace("-db", "")


def first_right(position: int | None) -> float:
    return float(position == 1)


def among_first(position: int | None) -> float:
    """1 for the first place, 0.8 for the second, down to 0.2 for the fifth."""
    return max(0, DEEPEST + 1 - position) / DEEPEST if position else 0.0


def standings(runs: Sequence[RunRecord], cases: CaseFolder) -> list[Standing]:
    ours = [run for run in runs if run.agent == FIRSTFAULT]
    our_first, our_five = _scores(ours, first_right, cases), _scores(ours, among_first, cases)
    found = []
    for agent, label in LABELS.items():
        own = [run for run in runs if run.agent == agent]
        if not own:
            continue
        first, five = _scores(own, first_right, cases), _scores(own, among_first, cases)
        comparable = agent != FIRSTFAULT and first.keys() == our_first.keys()
        found.append(
            Standing(
                agent=agent,
                label=label,
                cases=len(first),
                first_right=_rate(first),
                among_first=mean(five.values()),
                by_set=_by_set(first),
                turns=mean(run.turns for run in own),
                minutes=mean(run.seconds for run in own) / 60,
                public_cost_usd=mean(run.public_cost_usd for run in own),
                lead=paired_difference(our_first, first) if comparable else None,
                lead_among_first=paired_difference(our_five, five) if comparable else None,
            )
        )
    return found


def _rate(scores: Mapping[str, float]) -> Interval:
    """Give yes-or-no results an exact interval. A bootstrap sees no doubt in a perfect score."""
    if not set(scores.values()) <= {0, 1}:
        return confidence_interval(scores)
    # Loading SciPy takes a second, and most commands don't need it.
    from scipy.stats import binomtest

    right, cases = int(sum(scores.values())), len(scores)
    exact: Any = binomtest(right, cases).proportion_ci()
    return Interval(mean=right / cases, low=float(exact.low), high=float(exact.high))


def _scores(
    runs: Sequence[RunRecord], value: Callable[[int | None], float], cases: CaseFolder
) -> dict[str, float]:
    """Average the repeats of each case first, so every case counts the same."""
    found: dict[str, list[float]] = {}
    for run in runs:
        position = place(run.outcome.answer, cases.faulty_service(run.incident))
        found.setdefault(run.incident, []).append(value(position))
    return {case: mean(values) for case, values in sorted(found.items())}


def _by_set(scores: Mapping[str, float]) -> dict[str, float]:
    sets: dict[str, list[float]] = {}
    for case, score in scores.items():
        sets.setdefault(case.rsplit("-", 1)[0], []).append(score)
    return {name: mean(values) for name, values in sets.items()}


def to_markdown(found: Sequence[Standing]) -> str:
    sets = sorted({name for standing in found for name in standing.by_set})
    header = [
        "Agent",
        "Cases",
        "First answer right (95% interval)",
        "FirstFault's lead",
        "Avg@5",
        "FirstFault's lead",
        *sets,
        "Turns",
        "Minutes",
        "Cost",
    ]
    rows = [header, ["---"] * len(header)]
    for standing in found:
        by_set = [
            f"{standing.by_set[name]:.0%}" if name in standing.by_set else "" for name in sets
        ]
        rows.append(
            [
                standing.label,
                str(standing.cases),
                str(standing.first_right),
                standing.lead.in_points() if standing.lead else "",
                f"{standing.among_first:.1%}",
                standing.lead_among_first.in_points() if standing.lead_among_first else "",
                *by_set,
                f"{standing.turns:.0f}",
                f"{standing.minutes:.1f}",
                f"${standing.public_cost_usd:.2f}",
            ]
        )
    return "\n".join(f"| {' | '.join(cells)} |" for cells in rows) + "\n"
