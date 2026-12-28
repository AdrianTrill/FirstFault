"""Scores runs as RCAEval does: at which place does an agent name the faulty service?"""

import json
from collections.abc import Iterable, Sequence
from statistics import mean

from firstfault.rcaeval.cases import CaseFolder
from firstfault.report.statistics import confidence_interval, paired_difference
from firstfault.runs import RunRecord, RunStore
from firstfault.settings import REPOSITORY

# One run per case, because more cases tell more than repeats of the same ones.
RESULTS = {
    name: RunStore(REPOSITORY / "results" / "rcaeval" / name, repeats=repeats)
    for name, repeats in (("development", 2), ("final", 1))
}
LABELS = {
    "baro": "BARO, no language model",
    "reference": "RCAEval's reference agent",
    "firstfault": "FirstFault",
}
DEEPEST = 5


def place(answer: str | None, service: str) -> int | None:
    """Find the faulty service in a ranking of services and metrics, counting each service once."""
    ranks: list[str] = json.loads(answer)["ranks"] if answer else []
    services = list(dict.fromkeys(_to_service(rank) for rank in ranks))
    return services.index(service) + 1 if service in services else None


def _to_service(candidate: str) -> str:
    """Do as RCAEval's scorer: a metric counts for its service, a database for its owner."""
    return candidate.strip().lower().split("_")[0].replace("-db", "")


def first_right(position: int | None) -> float:
    """RCAEval calls the average of this AC@1."""
    return float(position == 1)


def among_first(position: int | None) -> float:
    """RCAEval calls the average of this Avg@5: 1 for the first place, down to 0.2 for the fifth."""
    return max(0, DEEPEST + 1 - position) / DEEPEST if position else 0.0


def places(runs: Iterable[RunRecord], agent: str, cases: CaseFolder) -> dict[str, list[int | None]]:
    found: dict[str, list[int | None]] = {}
    for run in runs:
        if run.agent == agent:
            service = cases.faulty_service(run.incident)
            found.setdefault(run.incident, []).append(place(run.outcome.answer, service))
    return dict(sorted(found.items()))


def to_markdown(runs: Sequence[RunRecord], cases: CaseFolder) -> str:
    agents = [agent for agent in LABELS if any(run.agent == agent for run in runs)]
    found = {agent: places(runs, agent, cases) for agent in agents}
    first = {
        agent: {case: mean(map(first_right, own)) for case, own in found[agent].items()}
        for agent in agents
    }
    five = {
        agent: {case: mean(map(among_first, own)) for case, own in found[agent].items()}
        for agent in agents
    }
    sets = sorted({case.rsplit("-", 1)[0] for own in found.values() for case in own})
    lines = [
        f"| Agent | Cases | First answer right (95% interval) | Avg@5 | {' | '.join(sets)} "
        "| Turns | Minutes | Cost |",
        "| --- |" + " --- |" * (6 + len(sets)),
    ]
    for agent in agents:
        own = [run for run in runs if run.agent == agent]
        by_set = []
        for name in sets:
            scores = [value for case, value in first[agent].items() if case.startswith(name)]
            by_set.append(f"{mean(scores):.0%}" if scores else "")
        lines.append(
            f"| {LABELS[agent]} | {len(first[agent])} | {confidence_interval(first[agent])} "
            f"| {mean(five[agent].values()):.1%} | {' | '.join(by_set)} "
            f"| {mean(run.turns for run in own):.0f} | {mean(run.seconds for run in own) / 60:.1f} "
            f"| ${mean(run.public_cost_usd for run in own):.2f} |"
        )
    for other in agents:
        if other != "firstfault" and first[other].keys() == first.get("firstfault", {}).keys():
            lines += [
                "",
                f"FirstFault minus {LABELS[other]}, paired by case: "
                f"{paired_difference(first['firstfault'], first[other])} for the first answer, "
                f"{paired_difference(five['firstfault'], five[other])} for Avg@5.",
            ]
    return "\n".join(lines) + "\n"
