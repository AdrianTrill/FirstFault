"""The rematch with HolmesGPT on SREGym."""

import json
import shutil
from pathlib import Path

import pytest

from firstfault.holmes.meter import Meter
from firstfault.runs import Outcome
from firstfault.scoring.score import Score
from firstfault.settings import ModelSettings
from firstfault.sregym.problems import draw, load_problems
from firstfault.sregym.results import (
    GradedRun,
    GradedStore,
    GradeError,
    grade_runs,
    import_causes,
    import_runs,
    missing_runs,
    read_calls,
    site_rematch,
    to_markdown,
)

# Stands in for the Python of SREGym, which runs its judge.
JUDGE = """#!/usr/bin/env python3
import json, os, sys
_, grader, source, target = sys.argv
assert os.environ["JUDGE_API_KEY"] == "none"
tasks = [json.loads(line) for line in open(source)]
with open(target, "w") as verdicts:
    for number, task in enumerate(tasks):
        # The second vote is always a no.
        passed = task["root_cause"] in task["answer"] and number != 1
        verdict = {"passed": passed, "score": 90 * passed, "checklists": [{"D1-Q1": "Yes"}]}
        print(json.dumps(verdict), file=verdicts)
"""
MODEL = ModelSettings(base_url="http://localhost:1/v1", api_key="none", name="made-up")


def test_the_practice_faults_are_the_first_ones_drawn() -> None:
    problems = load_problems()
    drawn = [*problems.practice, *problems.spare]
    twins = problems.left_out["The same fault as a drawn one, in another application"]

    assert draw([*drawn, *twins]) == drawn


def test_no_locked_fault_is_practised() -> None:
    problems = load_problems()
    others = [*problems.practice, *problems.spare, *sum(problems.left_out.values(), ())]

    assert len(problems.locked) == 17
    assert not {*problems.locked} & {*others}


@pytest.fixture
def played(tmp_path: Path) -> Path:
    """What SREGym leaves behind after both tools diagnosed one fault."""
    folder = tmp_path / "played" / "1231_1200" / "firstfault" / "bank_closed" / "run_1"
    (folder / "rematch").mkdir(parents=True)
    (folder / "fault-spec.json").write_text('{"root_cause": "The bank is closed"}')
    runs = {
        "firstfault-1": {"answer": "I think: The bank is closed."},
        "holmesgpt-1": {"answer": "The shop is broken."},
        "holmesgpt-2": {"answer": ""},
        "holmesgpt-3": {"answer": ""},
        "firstfault-2": {"error": "ConnectionError: no cluster"},
    }
    for name, ending in runs.items():
        tool, repeat = name.split("-")
        run = {"tool": tool, "repeat": int(repeat), "calls": f"m1/{name}", "seconds": 60.0}
        (folder / "rematch" / f"{name}.json").write_text(json.dumps(run | ending))
    (folder / "rematch" / "app.json").write_text("{}")
    return tmp_path / "played"


def test_played_faults_are_graded_and_compared(played: Path, tmp_path: Path) -> None:
    usage = {"input": 1000, "answer": 10, "reasoning": 90}
    calls = [
        *[{"run": "m1/firstfault-1", "status": 200, "usage": usage}] * 2,
        # Too long a question is the tool's own mistake. A busy server isn't.
        {"run": "m1/holmesgpt-2", "status": 400},
        {"run": "m1/holmesgpt-3", "status": 429},
    ]
    (tmp_path / "calls.jsonl").write_text("\n".join(map(json.dumps, calls)))
    python = tmp_path / "sregym" / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(JUDGE)
    python.chmod(0o755)
    results = GradedStore(tmp_path / "results")
    earlier = shutil.copytree(played, tmp_path / "earlier")
    for path in earlier.rglob("*-1.json"):
        path.write_text(path.read_text().replace("The", "At first, the"))

    broken = import_runs([played], read_calls(tmp_path / "calls.jsonl"), MODEL.name, results)
    with Meter(MODEL) as meter:
        grade_runs(results, tmp_path / "sregym", meter)

    assert broken == [
        "bank_closed firstfault-2: ConnectionError: no cluster",
        "bank_closed holmesgpt-3: the model didn't answer",
    ]
    right, wrong, silent = results.load()
    assert (right.turns, right.input_tokens, right.output_tokens) == (2, 2000, 200)
    assert [vote.passed for vote in right.votes] == [True, False, True]
    assert [run.score and run.score.value for run in (right, wrong, silent)] == [1, 0, 0]
    assert (len(wrong.votes), len(silent.votes)) == (3, 0)
    assert missing_runs(results) == [
        "FirstFault 0.3.0rc1 has 1 of 3 runs of bank_closed",
        "HolmesGPT 0.50.0 has 2 of 3 runs of bank_closed",
    ]

    # Taking the same runs over again keeps their grades, even if there was an earlier attempt.
    import_runs([earlier, played], read_calls(tmp_path / "calls.jsonl"), MODEL.name, results)
    text = to_markdown(results.load())
    assert "| All faults | 1 | 100.0% | 0.0% | +100.0 (+100.0 to +100.0) |" in text
    assert "| bank_closed | 100% | 0% |" in text


def test_a_fault_without_a_single_good_run_is_not_forgotten(played: Path, tmp_path: Path) -> None:
    (tmp_path / "calls.jsonl").write_text("")
    for path in played.rglob("*-?.json"):
        path.write_text(json.dumps(json.loads(path.read_text()) | {"answer": ""}))
    results = GradedStore(tmp_path / "results")

    # None of these runs asked the model anything, so none of them has failed.
    broken = import_runs([played], read_calls(tmp_path / "calls.jsonl"), MODEL.name, results)

    assert (len(broken), len(missing_runs(results))) == (5, 2)


def test_an_answer_keeps_waiting_if_the_judge_stops(played: Path, tmp_path: Path) -> None:
    python = tmp_path / "sregym" / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("#!/bin/sh\nexit 1\n")
    python.chmod(0o755)
    (tmp_path / "calls.jsonl").write_text("")
    results = GradedStore(tmp_path / "results")
    import_runs([played], read_calls(tmp_path / "calls.jsonl"), MODEL.name, results)

    with Meter(MODEL) as meter, pytest.raises(GradeError):
        grade_runs(results, tmp_path / "sregym", meter)

    assert all(run.score is None for run in results.load() if run.outcome.answer)


def test_a_later_version_is_shown_next_to_the_match(tmp_path: Path) -> None:
    results = GradedStore(tmp_path / "results", repeats=1)
    folder = tmp_path / "saved" / "bank_closed"
    folder.mkdir(parents=True)
    (folder / "fault-spec.json").write_text('{"root_cause": "The bank is closed"}')
    for agent, value in (("firstfault", 0), ("holmesgpt", 1), ("firstfault-9.0", 1)):
        run = GradedRun(
            agent=agent,
            incident="bank_closed",
            repeat=1,
            model="made-up",
            outcome=Outcome(answer="It is closed.", finished=True),
            turns=1,
            seconds=1,
            input_tokens=1,
            output_tokens=1,
            public_cost_usd=0,
            score=Score(value=value),
        )
        results.add(run)

    import_causes([folder], results)

    assert not missing_runs(results)
    shown = site_rematch(results.load(), {"bank_closed": "The bank is closed"})
    assert shown.standings[-1].label == "FirstFault 9.0, made after seeing these faults"
    assert shown.lead.mean == -1
    assert shown.faults[0].passed == {"firstfault": 0, "holmesgpt": 1, "firstfault-9.0": 1}
