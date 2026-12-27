"""Summarises scored runs as Markdown: the agents, what each step adds, and every incident."""

from collections.abc import Iterable, Mapping, Sequence, Set
from statistics import mean

from pydantic import BaseModel

from firstfault.report.statistics import Interval, confidence_interval, paired_difference
from firstfault.runs import RunRecord

BASELINE, FIRSTFAULT = "baseline", "firstfault"
# Each version adds to the one before, except the last. A step means the answer after that step.
VERSIONS = [
    ("Standard agent", BASELINE, None),
    ("FirstFault's tools, in one conversation", "tools-only", None),
    ("+ timeline", "with-timeline", None),
    ("+ rule about edits", "with-rule", None),
    ("+ suspects listed, all named", FIRSTFAULT, "suspects"),
    ("+ each suspect tested", FIRSTFAULT, "tests"),
    ("+ symptoms dropped = FirstFault", FIRSTFAULT, None),
    ("FirstFault without the rule about edits", "with-steps", None),
]


class GroupResult(BaseModel, frozen=True):
    """Both agents on the incidents where the rule about edits applies, or on all others."""

    label: str
    incidents: int
    baseline: float
    firstfault: float
    difference: Interval


class AgentSummary(BaseModel, frozen=True):
    agent: str
    runs: int
    score: float
    finished: float
    turns: float
    minutes: float
    public_cost_usd: float


def incident_scores(
    runs: Iterable[RunRecord], agent: str, step: str | None = None
) -> dict[str, float]:
    """Average the repeats of each incident first, so every incident counts the same."""
    values: dict[str, list[float]] = {}
    for run in runs:
        score = run.draft_scores.get(step) if step else run.score
        if run.agent == agent and run.score is not None:
            values.setdefault(run.incident, []).append(score.value if score else 0.0)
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


def group_results(runs: Sequence[RunRecord], with_rule: Set[str]) -> list[GroupResult]:
    theirs, ours = incident_scores(runs, BASELINE), incident_scores(runs, FIRSTFAULT)
    groups = [
        ("Rule about edits applies", theirs.keys() & with_rule),
        ("All others", theirs.keys() - with_rule),
    ]
    return [
        GroupResult(
            label=label,
            incidents=len(names),
            baseline=mean(theirs[name] for name in names),
            firstfault=mean(ours[name] for name in names),
            difference=paired_difference(_only(ours, names), _only(theirs, names)),
        )
        for label, names in groups
        if names
    ]


def _only(scores: Mapping[str, float], names: Iterable[str]) -> dict[str, float]:
    return {name: scores[name] for name in sorted(names)}


def to_markdown(runs: Sequence[RunRecord], with_rule: Set[str]) -> str:
    agents = [
        agent
        for agent in dict.fromkeys(agent for _, agent, _ in VERSIONS)
        if incident_scores(runs, agent)
    ]
    scores = {agent: incident_scores(runs, agent) for agent in agents}
    parts = [_agents(runs, agents, scores)]
    if BASELINE in scores and scores.get(FIRSTFAULT, {}).keys() == scores[BASELINE].keys():
        difference = paired_difference(scores[FIRSTFAULT], scores[BASELINE])
        parts.append(f"FirstFault minus the standard agent, paired by incident: {difference}")
        parts.append(_groups(group_results(runs, with_rule)))
    if len(agents) > 2:
        parts.append(_steps(runs))
    incidents = sorted({incident for own in scores.values() for incident in own})
    rows = [[name, *(_percent(scores[agent].get(name)) for agent in agents)] for name in incidents]
    parts.append(_table(["Incident", *agents], rows))
    return "\n\n".join(parts) + "\n"


def _agents(
    runs: Sequence[RunRecord], agents: Sequence[str], scores: Mapping[str, Mapping[str, float]]
) -> str:
    header = ["Agent", "Score (95% interval)", "Runs", "Finished", "Turns", "Minutes", "Cost"]
    rows = []
    for summary in (summarise(runs, agent) for agent in agents):
        rows.append(
            [
                summary.agent,
                str(confidence_interval(scores[summary.agent])),
                str(summary.runs),
                f"{summary.finished:.0%}",
                f"{summary.turns:.0f}",
                f"{summary.minutes:.1f}",
                f"${summary.public_cost_usd:.2f}",
            ]
        )
    return _table(header, rows)


def _groups(groups: Sequence[GroupResult]) -> str:
    header = ["Incidents", "Number", BASELINE, FIRSTFAULT, "Difference (95% interval)"]
    rows = [
        [g.label, str(g.incidents), f"{g.baseline:.1%}", f"{g.firstfault:.1%}", str(g.difference)]
        for g in groups
    ]
    return _table(header, rows)


def _steps(runs: Sequence[RunRecord]) -> str:
    rows = []
    for label, agent, step in VERSIONS:
        if own := incident_scores(runs, agent, step):
            rows.append([label, f"{mean(own.values()):.1%}"])
    return _table(["What each part adds", "Score"], rows)


def _percent(value: float | None) -> str:
    return "" if value is None else f"{value:.0%}"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(f"| {' | '.join(cells)} |" for cells in lines)
