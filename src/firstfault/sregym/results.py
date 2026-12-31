"""Reads what the rematch left behind, lets SREGym's judge grade it, and compares both tools."""

import json
import os
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from pydantic import BaseModel
from stirrup.core.models import TokenUsage

from firstfault.holmes.meter import Meter
from firstfault.model import public_cost
from firstfault.report.match import (
    by_case,
    compare,
    comparison_table,
    standing,
    standings_table,
    table,
)
from firstfault.runs import Outcome, RunRecord, RunStore
from firstfault.scoring.score import Score
from firstfault.settings import REPOSITORY

FIRSTFAULT, HOLMESGPT = "firstfault", "holmesgpt"
LABELS = {FIRSTFAULT: "FirstFault", HOLMESGPT: "HolmesGPT 0.50.0"}
VOTES = 3
GRADER = REPOSITORY / "integrations" / "sregym" / "grade.py"


class GradeError(RuntimeError):
    """SREGym's judge gave no verdict, so the answers stay without a score."""


@dataclass(frozen=True)
class Calls:
    """The calls to the model, by run."""

    answered: dict[str, list[TokenUsage]] = field(default_factory=dict)
    # Runs in which the model's server failed, which is no tool's fault.
    outages: set[str] = field(default_factory=set)


class Verdict(BaseModel, frozen=True):
    """SREGym's judge asks nine questions about an answer. It passes with 70%."""

    passed: bool
    score: float | None
    checklists: tuple[dict[str, str], ...]


class GradedRun(RunRecord, frozen=True):
    votes: tuple[Verdict, ...] = ()


class GradedStore(RunStore):
    def load(self) -> Sequence[GradedRun]:
        paths = sorted(self.root.glob("*/*.json"))
        return [GradedRun.model_validate_json(path.read_text("utf-8")) for path in paths]

    @property
    def causes(self) -> Path:
        """The root cause of every fault that was played, in SREGym's words."""
        return self.root / "root-causes.json"


def read_calls(log: Path) -> Calls:
    calls = Calls()
    for line in log.read_text("utf-8").splitlines():
        match json.loads(line):
            case {"status": 200, "run": run, "usage": usage}:
                calls.answered.setdefault(run, []).append(TokenUsage.model_validate(usage))
            case {"status": status, "run": run} if status == 429 or status >= 500:
                calls.outages.add(run)
    return calls


def import_runs(folder: Path, calls: Calls, model: str, results: GradedStore) -> list[str]:
    """Add the runs that SREGym left in a folder, and return those that have to be repeated."""
    causes = json.loads(results.causes.read_text("utf-8")) if results.causes.exists() else {}
    broken = []
    for spec in sorted(folder.rglob("fault-spec.json")):
        # SREGym's folders are <problem>/run_1/.
        problem = spec.parent.parent.name
        causes[problem] = json.loads(spec.read_text("utf-8"))["root_cause"]
        for path in sorted(spec.parent.glob("rematch/*-?.json")):
            played = json.loads(path.read_text("utf-8"))
            run = played["calls"]
            if "error" in played:
                broken.append(f"{problem} {path.stem}: {played['error']}")
            elif not played["answer"] and run in calls.outages:
                broken.append(f"{problem} {path.stem}: the model didn't answer")
            else:
                results.save(_record(problem, played, calls.answered.get(run, []), model))
    results.root.mkdir(parents=True, exist_ok=True)
    results.causes.write_text(json.dumps(causes, indent=1, sort_keys=True) + "\n", "utf-8")
    return broken


def _record(
    problem: str, played: Mapping[str, Any], calls: Sequence[TokenUsage], model: str
) -> GradedRun:
    answer = played["answer"] or None
    return GradedRun(
        agent=played["tool"],
        incident=problem,
        repeat=played["repeat"],
        model=model,
        outcome=Outcome(answer=answer, finished=answer is not None),
        turns=len(calls),
        seconds=played["seconds"],
        input_tokens=sum(call.input for call in calls),
        output_tokens=sum(call.output for call in calls),
        public_cost_usd=round(public_cost(calls), 4),
    )


def grade_runs(results: GradedStore, sregym: Path, meter: Meter) -> None:
    """Grade every answer that has no score yet, three times. The majority counts."""
    causes = json.loads(results.causes.read_text("utf-8"))
    waiting = [run for run in results.load() if run.score is None]
    answered = [run for run in waiting if run.outcome.answer]
    tasks = [
        {"answer": run.outcome.answer, "root_cause": causes[run.incident]}
        for run in answered
        for _ in range(VOTES)
    ]
    verdicts = _ask_judge(tasks, sregym, meter) if tasks else []
    votes = {id(run): (*verdicts[VOTES * i : VOTES * (i + 1)],) for i, run in enumerate(answered)}
    for run in waiting:
        own = votes.get(id(run), ())
        passed = sum(vote.passed for vote in own) > VOTES / 2
        results.save(run.model_copy(update={"votes": own, "score": Score(value=float(passed))}))


def _ask_judge(tasks: Iterable[dict[str, Any]], sregym: Path, meter: Meter) -> list[Verdict]:
    environment = {
        "JUDGE_MODEL_ID": f"openai/{meter.model.name}",
        "JUDGE_API_BASE": meter.start("judge"),
        "JUDGE_API_KEY": "none",
    }
    with TemporaryDirectory() as folder:
        source, target = Path(folder, "answers.jsonl"), Path(folder, "verdicts.jsonl")
        source.write_text("".join(f"{json.dumps(task)}\n" for task in tasks), "utf-8")
        python = sregym.resolve() / ".venv" / "bin" / "python"
        done = subprocess.run(
            [python, GRADER, source, target], cwd=sregym, env=os.environ | environment
        )
        if done.returncode:
            raise GradeError("SREGym's judge stopped with an error")
        lines = target.read_text("utf-8").splitlines()
        return [Verdict.model_validate_json(line) for line in lines]


def to_markdown(runs: Sequence[GradedRun]) -> str:
    scores = {tool: by_case(runs, tool) for tool in LABELS}
    faults = sorted(scores[FIRSTFAULT])
    lead = compare("All faults", scores[FIRSTFAULT], scores[HOLMESGPT], faults)
    return "\n".join(
        [
            standings_table([standing(runs, tool, label) for tool, label in LABELS.items()]),
            comparison_table(LABELS[FIRSTFAULT], LABELS[HOLMESGPT], [lead]),
            table(
                ["Fault", *LABELS.values()],
                [[fault, *(f"{scores[tool][fault]:.0%}" for tool in LABELS)] for fault in faults],
            ),
        ]
    )
