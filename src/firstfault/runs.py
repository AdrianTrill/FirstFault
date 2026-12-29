"""One JSON file per run, so an interrupted experiment continues where it stopped."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from firstfault.scoring.score import Score
from firstfault.settings import REPOSITORY

REPEATS = 3
TRANSCRIPTS = REPOSITORY / "data" / "transcripts"


class Outcome(BaseModel, frozen=True):
    """What an agent hands back: the exact text of its answer, and whether it called finish."""

    answer: str | None
    finished: bool
    memory_kills: int = 0
    # What the answer would have been after each earlier step, to measure what the step adds.
    drafts: dict[str, str] = {}


class RunRecord(BaseModel, frozen=True):
    agent: str
    incident: str
    repeat: int
    model: str
    outcome: Outcome
    turns: int
    seconds: float
    input_tokens: int
    output_tokens: int
    public_cost_usd: float
    score: Score | None = None
    draft_scores: dict[str, Score] = {}


@dataclass(frozen=True)
class RunStore:
    root: Path
    repeats: int = REPEATS

    def save(self, record: RunRecord) -> None:
        path = self.root / record.agent / f"{record.incident}-{record.repeat}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(record.model_dump_json(indent=2) + "\n", "utf-8")

    def load(self) -> Sequence[RunRecord]:
        paths = sorted(self.root.glob("*/*.json"))
        return [RunRecord.model_validate_json(path.read_text("utf-8")) for path in paths]

    def missing(self, agent: str, incidents: Sequence[str]) -> list[tuple[str, int]]:
        """List the runs still to do: every incident once, then again for the next repeat."""
        done = {(run.incident, run.repeat) for run in self.load() if run.agent == agent}
        planned = [(name, repeat) for repeat in range(1, self.repeats + 1) for name in incidents]
        return [run for run in planned if run not in done]

    def log_setup_failure(self, agent: str, incident: str, repeat: int, error: Exception) -> None:
        """Keep only the error's type, because messages can contain the server's address."""
        entry = {
            "time": datetime.now(UTC).isoformat(timespec="seconds"),
            "agent": agent,
            "incident": incident,
            "repeat": repeat,
            "error": type(error).__name__,
        }
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / "setup-failures.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")


RESULTS = {name: RunStore(REPOSITORY / "results" / name) for name in ("development", "final")}
