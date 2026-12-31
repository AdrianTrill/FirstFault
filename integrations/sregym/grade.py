"""Grades answers with SREGym's own judge: its prompt, its nine questions and its pass mark.

    cd <SREGym> && .venv/bin/python <this file> <answers.jsonl> <verdicts.jsonl>

Every line of the first file has an answer and the root_cause from SREGym's fault-spec.json. The
second file gets one verdict for each. As for every run of SREGym, JUDGE_MODEL_ID, JUDGE_API_BASE
and JUDGE_API_KEY choose the model.
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path.cwd()))
from sregym.conductor.oracles.llm_as_a_judge.llm_as_a_judge_oracle import LLMAsAJudgeOracle

PARALLEL = 6
ATTEMPTS = 5
PAUSE_SECONDS = 30


def grade(line: str) -> str:
    task = json.loads(line)
    judge = LLMAsAJudgeOracle(problem=None, expected=task["root_cause"])
    for _ in range(ATTEMPTS):
        verdict = judge.evaluate(task["answer"])
        reports: list[dict[str, Any]] = verdict.get("oracles") or [verdict]
        answers = [{item["id"]: item["answer"] for item in each["checklist"]} for each in reports]
        # If its questions have no answers, the judge has failed, and not the tool.
        if all(answers):
            passed, score = verdict["success"], verdict["accuracy"]
            return json.dumps({"passed": passed, "score": score, "checklists": answers})
        time.sleep(PAUSE_SECONDS)
    raise RuntimeError("The judge gave no verdict")


def main() -> None:
    source, target = map(Path, sys.argv[1:])
    with ThreadPoolExecutor(PARALLEL) as judges:
        verdicts = [*judges.map(grade, source.read_text("utf-8").splitlines())]
    target.write_text("".join(f"{verdict}\n" for verdict in verdicts), "utf-8")


if __name__ == "__main__":
    main()
