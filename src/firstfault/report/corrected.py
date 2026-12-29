"""Shows what is left of the result once the benchmark's flawed answers are out of the way."""

import json
import re
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet

from firstfault.report.answers import Flaw
from firstfault.report.summary import standings, standings_table
from firstfault.runs import RunRecord
from firstfault.scoring.score import Score

WORKLOADS = ("Deployment", "Pod")
POD_SUFFIX = re.compile(r"-[a-z0-9]{6,10}-[a-z0-9]{5}$")


def correct(runs: Sequence[RunRecord], flaws: Mapping[str, Flaw]) -> list[RunRecord]:
    """Score the runs again, with what broke the application where the data shows it."""
    return [
        run.model_copy(update={"score": Score(value=_score(run, set(flaws[run.incident].instead)))})
        if run.incident in flaws and flaws[run.incident].instead
        else run
        for run in runs
    ]


def _score(run: RunRecord, broken: AbstractSet[str]) -> float:
    """The benchmark's own rule: 0 if anything is missed, otherwise the share that is right."""
    factors = json.loads(run.outcome.answer or "{}").get("contributing_factors", [])
    named = {tuple(factor["name"].split("/")[1:]) for factor in factors}
    workloads = {POD_SUFFIX.sub("", name) for kind, name in named if kind in WORKLOADS}
    return len(broken) / len(named) if named and broken <= workloads else 0.0


def flaws_section(runs: Sequence[RunRecord], flaws: Mapping[str, Flaw]) -> str:
    """List the flawed answers, and compare the agents without them and with corrections."""
    played = {run.incident for run in runs}
    found = {name: flaw for name, flaw in sorted(flaws.items()) if name in played}
    if not found:
        return ""
    rows = [f"| {name} | {flaw.kind} | {flaw.explanation} |" for name, flaw in found.items()]
    named = {"group": "Answer doesn't fit the data", "others": "Answer fits the data"}
    corrected = standings(correct(runs, found), {n for n, flaw in found.items() if flaw.instead})
    return "\n".join(
        [
            "## Without the benchmark's flawed answers",
            "",
            f"In {len(found)} of {len(played)} incidents, the expected answer doesn't fit the "
            "recorded data. Code finds them, without looking at any score:",
            "",
            "| Incident | Flaw | What the data shows |",
            "| --- | --- | --- |",
            *rows,
            "",
            standings_table(standings(runs, found.keys()), **named),
            "",
            "The same, if the restarted services were the answer where a flag never loaded:",
            "",
            standings_table(corrected, group="Corrected answers"),
        ]
    )
