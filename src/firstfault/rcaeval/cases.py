"""Finds RCAEval's cases on disk, as its own tool exports them for agents.

The export hides each case behind a number and keeps the answers in separate files.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from firstfault.data.download import Incident
from firstfault.settings import REPOSITORY

VERSION = "1.12.3"


class CaseInfo(BaseModel, frozen=True):
    """What every agent is told about a case."""

    system: str
    inject_time: int
    candidate_services: list[str]

    @property
    def fault(self) -> datetime:
        return datetime.fromtimestamp(self.inject_time, UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class CaseFolder:
    root: Path = REPOSITORY / "data" / "rcaeval"

    def incident(self, name: str, /) -> Incident:
        folder = self.root / "tasks" / name.rsplit("-", 1)[0] / "cases" / name
        return Incident(folder, self.root / "databases")

    def answer(self, name: str, /) -> Path:
        return self.root / "tasks" / f"{name.rsplit('-', 1)[0]}.answers.jsonl"

    def faulty_service(self, name: str) -> str:
        lines = self.answer(name).read_text("utf-8").splitlines()
        labels = {label["case_id"]: label for label in map(json.loads, lines)}
        return str(labels[name]["service"])


def read_info(case: Path) -> CaseInfo:
    return CaseInfo.model_validate_json((case / "task.json").read_text("utf-8"))
