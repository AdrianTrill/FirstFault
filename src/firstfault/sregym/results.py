"""Reads what the rematch left behind, lets SREGym's judge grade it, and compares both tools."""

import json
import os
import subprocess
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import batched
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from pydantic import BaseModel
from stirrup.core.models import TokenUsage

from firstfault.holmes.meter import Meter
from firstfault.model import public_cost
from firstfault.report.match import (
    Standing,
    by_case,
    compare,
    comparison_table,
    standing,
    standings_table,
    table,
    tools_in,
)
from firstfault.report.statistics import Interval
from firstfault.runs import Outcome, RunRecord, RunStore
from firstfault.scoring.score import Score
from firstfault.settings import REPOSITORY

FIRSTFAULT, HOLMESGPT = "firstfault", "holmesgpt"
LABELS = {FIRSTFAULT: "FirstFault 0.3.0rc1", HOLMESGPT: "HolmesGPT 0.50.0"}
VOTES = 3
# Verdicts are saved after this many answers, because the judge can stop at any time.
AT_ONCE = 6
GRADER = REPOSITORY / "integrations" / "sregym" / "grade.py"


class GradeError(RuntimeError):
    """SREGym's judge gave no verdict, so the answers stay without a score."""


@dataclass(frozen=True)
class Calls:
    """The calls to the model, by run."""

    answered: dict[str, list[TokenUsage]] = field(default_factory=dict)
    # Runs that asked anything at all. The others never reached the model.
    heard: set[str] = field(default_factory=set)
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

    def add(self, run: GradedRun) -> None:
        """Save a run, but keep one that is graded already."""
        known = {(old.agent, old.incident, old.repeat): old for old in self.load()}
        old = known.get((run.agent, run.incident, run.repeat))
        if old is None or old.score is None or old.outcome != run.outcome:
            self.save(run)

    @property
    def causes(self) -> Path:
        """The root cause of every fault that was played, in SREGym's words."""
        return self.root / "root-causes.json"

    def write_causes(self, causes: Mapping[str, str]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.causes.write_text(json.dumps(causes, indent=1, sort_keys=True) + "\n", "utf-8")


def read_calls(log: Path) -> Calls:
    calls = Calls()
    for line in log.read_text("utf-8").splitlines():
        call = json.loads(line)
        calls.heard.add(call["run"])
        match call:
            case {"status": 200, "run": run, "usage": usage}:
                calls.answered.setdefault(run, []).append(TokenUsage.model_validate(usage))
            case {"status": status, "run": run} if status == 429 or status >= 500:
                calls.outages.add(run)
    return calls


def import_runs(
    folders: Sequence[Path], calls: Calls, model: str, results: GradedStore
) -> list[str]:
    """Add the runs that SREGym left in some folders, and return those that have to be repeated."""
    causes = json.loads(results.causes.read_text("utf-8")) if results.causes.exists() else {}
    # SREGym's folders are <problem>/run_1/. If a fault was played again, only the last time counts.
    specs = {
        spec.parent.parent.name: spec
        for folder in folders
        for spec in sorted(folder.rglob("fault-spec.json"))
    }
    broken = []
    for problem, spec in specs.items():
        causes[problem] = json.loads(spec.read_text("utf-8"))["root_cause"]
        for path in sorted(spec.parent.glob("rematch/*-?.json")):
            played = json.loads(path.read_text("utf-8"))
            run = played["calls"]
            if "error" in played:
                broken.append(f"{problem} {path.stem}: {played['error']}")
            elif not played["answer"] and (run in calls.outages or run not in calls.heard):
                broken.append(f"{problem} {path.stem}: the model didn't answer")
            else:
                results.add(_record(problem, played, calls.answered.get(run, []), model))
    results.write_causes(causes)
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
    for run in waiting:
        if not run.outcome.answer:
            results.save(run.model_copy(update={"score": Score(value=0.0)}))
    for answered in batched((run for run in waiting if run.outcome.answer), AT_ONCE):
        tasks = [
            {"answer": run.outcome.answer, "root_cause": causes[run.incident]}
            for run in answered
            for _ in range(VOTES)
        ]
        verdicts = batched(_ask_judge(tasks, sregym, meter), VOTES)
        for run, votes in zip(answered, verdicts, strict=True):
            score = Score(value=float(sum(vote.passed for vote in votes) > VOTES / 2))
            results.save(run.model_copy(update={"votes": votes, "score": score}))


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


def import_causes(folders: Sequence[Path], results: GradedStore) -> None:
    """Note what was broken in some saved clusters, for the judge."""
    causes = json.loads(results.causes.read_text("utf-8")) if results.causes.exists() else {}
    for folder in folders:
        spec = json.loads((folder / "fault-spec.json").read_text("utf-8"))
        causes[folder.name] = spec["root_cause"]
    results.write_causes(causes)


def label_of(tool: str) -> str:
    """Later versions are called after their number, such as firstfault-0.3.0."""
    number = tool.removeprefix("firstfault-")
    return LABELS.get(tool, f"FirstFault {number}, made after seeing these faults")


class FaultScores(BaseModel, frozen=True):
    """How often each tool found the cause of one fault, which is described in a few words."""

    fault: str
    what: str
    passed: dict[str, float]


class SiteRematch(BaseModel, frozen=True):
    """What the website shows: both tools, and the latest version of FirstFault."""

    standings: list[Standing]
    lead: Interval
    faults: list[FaultScores]


def site_rematch(runs: Sequence[GradedRun], descriptions: Mapping[str, str]) -> SiteRematch:
    *_, latest = tools_in(runs, LABELS)
    shown = list(dict.fromkeys([*LABELS, latest]))
    scores = {tool: by_case(runs, tool) for tool in shown}

    def difference(fault: str) -> float:
        return abs(scores[FIRSTFAULT][fault] - scores[HOLMESGPT][fault])

    # The faults that tell the tools apart come first.
    faults = sorted(sorted(scores[FIRSTFAULT]), key=difference, reverse=True)
    return SiteRematch(
        standings=[standing(runs, tool, label_of(tool)) for tool in shown],
        lead=compare("", scores[FIRSTFAULT], scores[HOLMESGPT], faults).lead,
        faults=[
            FaultScores(
                fault=fault,
                what=descriptions[fault],
                passed={tool: scores[tool][fault] for tool in shown},
            )
            for fault in faults
        ],
    )


def missing_runs(results: GradedStore) -> list[str]:
    """List what is still to be played, because both tools need all runs of every fault."""
    played = Counter((run.agent, run.incident) for run in results.load() if run.score)
    return [
        f"{LABELS[tool]} has {played[tool, fault]} of {results.repeats} runs of {fault}"
        for fault in json.loads(results.causes.read_text("utf-8"))
        for tool in LABELS
        if played[tool, fault] < results.repeats
    ]


def standings(runs: Sequence[GradedRun]) -> str:
    """How often each tool found the cause, whoever has played."""
    return standings_table(
        [standing(runs, tool, label_of(tool)) for tool in tools_in(runs, LABELS)]
    )


def to_markdown(runs: Sequence[GradedRun]) -> str:
    played = tools_in(runs, LABELS)
    scores = {tool: by_case(runs, tool) for tool in played}
    faults = sorted(scores[FIRSTFAULT])
    lead = compare("All faults", scores[FIRSTFAULT], scores[HOLMESGPT], faults)
    return "\n".join(
        [
            standings(runs),
            comparison_table(LABELS[FIRSTFAULT], LABELS[HOLMESGPT], [lead]),
            table(
                ["Fault", *map(label_of, played)],
                [[fault, *(f"{scores[tool][fault]:.0%}" for tool in played)] for fault in faults],
            ),
        ]
    )
