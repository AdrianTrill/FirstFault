"""Summarises scored runs as Markdown: the agents and every incident."""

from collections.abc import Iterable, Sequence
from statistics import mean

from pydantic import BaseModel

from firstfault.runs import RunRecord


class AgentSummary(BaseModel, frozen=True):
    agent: str
    runs: int
    score: float
    finished: float
    turns: float
    minutes: float
    public_cost_usd: float


def incident_scores(runs: Iterable[RunRecord], agent: str) -> dict[str, float]:
    """Average the repeats of each incident first, so every incident counts the same."""
    values: dict[str, list[float]] = {}
    for run in runs:
        if run.agent == agent and run.score is not None:
            values.setdefault(run.incident, []).append(run.score.value)
    return {incident: mean(scores) for incident, scores in sorted(values.items())}


def summarise(runs: Sequence[RunRecord], agent: str) -> AgentSummary:
    own = [run for run in runs if run.agent == agent and run.score is not None]
    return AgentSummary(
        agent=agent,
        runs=len(own),
        score=mean(incident_scores(own, agent).values()),
        finished=mean(run.outcome.finished for run in own),
        turns=mean(run.turns for run in own),
        minutes=mean(run.seconds for run in own) / 60,
        public_cost_usd=mean(run.public_cost_usd for run in own),
    )


def to_markdown(runs: Sequence[RunRecord]) -> str:
    agents = sorted({run.agent for run in runs if run.score is not None})
    scores = {agent: incident_scores(runs, agent) for agent in agents}
    incidents = sorted({incident for own in scores.values() for incident in own})
    header = ["Agent", "Score", "Runs", "Finished", "Turns", "Minutes", "Cost"]
    rows = [
        [
            s.agent,
            f"{s.score:.1%}",
            str(s.runs),
            f"{s.finished:.0%}",
            f"{s.turns:.0f}",
            f"{s.minutes:.1f}",
            f"${s.public_cost_usd:.2f}",
        ]
        for s in (summarise(runs, agent) for agent in agents)
    ]
    per_incident = [
        [name, *(_percent(scores[agent].get(name)) for agent in agents)] for name in incidents
    ]
    return f"{_table(header, rows)}\n\n{_table(['Incident', *agents], per_incident)}\n"


def _percent(value: float | None) -> str:
    return "" if value is None else f"{value:.0%}"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(f"| {' | '.join(cells)} |" for cells in lines)
