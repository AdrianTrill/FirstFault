"""Summarises scored runs as Markdown: the agents, what each step adds, and every incident."""

from collections.abc import Iterable, Mapping, Sequence, Set
from statistics import mean

from pydantic import BaseModel

from firstfault.report.statistics import Interval, confidence_interval, paired_difference
from firstfault.runs import RunRecord

BASELINE, BASELINE_WITH_RULE = "baseline", "baseline-with-rule"
ONE_CONVERSATION, FIRSTFAULT, VERSION_2 = "with-rule", "firstfault", "firstfault-2"
# What was played, from simple to complete. A step means the answer after that step.
VERSIONS = [
    ("Standard agent", BASELINE, None),
    ("Standard agent, given the rule about edits", BASELINE_WITH_RULE, None),
    ("One conversation with FirstFault's tools", "tools-only", None),
    ("One conversation with tools and timeline", "with-timeline", None),
    ("One conversation with tools, timeline and rule", ONE_CONVERSATION, None),
    ("FirstFault, had it named every suspect it listed", FIRSTFAULT, "suspects"),
    ("FirstFault, had it named every suspect that passed its test", FIRSTFAULT, "tests"),
    ("FirstFault, with its four steps", FIRSTFAULT, None),
    ("FirstFault without the rule about edits", "with-steps", None),
    ("FirstFault 2, a checklist in one conversation", VERSION_2, None),
]
# FirstFault's lead, part by part: an agent that has the part, and the same without it.
SHARES = [
    ("The rule about edits", BASELINE_WITH_RULE, BASELINE),
    ("Tools, timeline and other instructions", ONE_CONVERSATION, BASELINE_WITH_RULE),
    ("The four separate steps", FIRSTFAULT, ONE_CONVERSATION),
]


class Parts[T](BaseModel, frozen=True):
    """A result on all incidents, on those where the rule about edits applies, and on all others."""

    everywhere: T
    with_rule: T
    elsewhere: T


class Standing(BaseModel, frozen=True):
    """An agent's average score, and how far FirstFault is ahead of it."""

    agent: str
    label: str
    interval: Interval
    score: Parts[float]
    lead: Parts[Interval]


class Share(BaseModel, frozen=True):
    """How many points one part of FirstFault adds. All shares together are its lead."""

    label: str
    points: Interval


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


def standings(runs: Sequence[RunRecord], with_rule: Set[str]) -> list[Standing]:
    """Compare FirstFault with every agent that played the same incidents."""
    ours = incident_scores(runs, FIRSTFAULT)
    groups = (ours.keys(), ours.keys() & with_rule, ours.keys() - with_rule)
    found = []
    for label, agent, step in VERSIONS:
        theirs = {} if step else incident_scores(runs, agent)
        if all(groups) and theirs.keys() == ours.keys():
            scores = [mean(theirs[name] for name in names) for names in groups]
            leads = [
                paired_difference(_only(ours, names), _only(theirs, names)) for names in groups
            ]
            found.append(
                Standing(
                    agent=agent,
                    label=label,
                    interval=confidence_interval(theirs),
                    score=Parts(everywhere=scores[0], with_rule=scores[1], elsewhere=scores[2]),
                    lead=Parts(everywhere=leads[0], with_rule=leads[1], elsewhere=leads[2]),
                )
            )
    return found


def shares(runs: Sequence[RunRecord]) -> list[Share]:
    """Split FirstFault's lead over the standard agent, if all versions in between were played."""
    found = []
    for label, version, without in SHARES:
        having, lacking = incident_scores(runs, version), incident_scores(runs, without)
        if not lacking or having.keys() != lacking.keys():
            return []
        found.append(Share(label=label, points=paired_difference(having, lacking)))
    return found


def _only(scores: Mapping[str, float], names: Iterable[str]) -> dict[str, float]:
    return {name: scores[name] for name in sorted(names)}


def standings_table(found: Sequence[Standing]) -> str:
    """Show each agent's score, and how many points FirstFault is ahead with a 95% interval."""
    parts = {
        "everywhere": "All incidents",
        "with_rule": "Rule about edits applies",
        "elsewhere": "All others",
    }
    header = ["Agent", *(cell for label in parts.values() for cell in (label, "FirstFault's lead"))]
    rows = []
    for standing in found:
        cells = []
        for part in parts:
            lead: Interval = getattr(standing.lead, part)
            score = f"{getattr(standing.score, part):.1%}"
            cells += [score, "" if standing.agent == FIRSTFAULT else lead.in_points()]
        rows.append([standing.agent, *cells])
    return _table(header, rows)


def to_markdown(runs: Sequence[RunRecord], with_rule: Set[str]) -> str:
    agents = [
        agent
        for agent in dict.fromkeys(agent for _, agent, _ in VERSIONS)
        if incident_scores(runs, agent)
    ]
    scores = {agent: incident_scores(runs, agent) for agent in agents}
    parts = [_agents(runs, agents, scores)]
    if found := standings(runs, with_rule):
        parts.append(standings_table(found))
    if found_shares := shares(runs):
        rows = [[share.label, share.points.in_points()] for share in found_shares]
        parts.append(_table(["What FirstFault's lead is made of", "Points"], rows))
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


def _steps(runs: Sequence[RunRecord]) -> str:
    rows = []
    for label, agent, step in VERSIONS:
        if own := incident_scores(runs, agent, step):
            rows.append([label, f"{mean(own.values()):.1%}"])
    return _table(["Version", "Score"], rows)


def _percent(value: float | None) -> str:
    return "" if value is None else f"{value:.0%}"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(f"| {' | '.join(cells)} |" for cells in lines)
