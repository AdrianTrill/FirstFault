"""HolmesGPT's own test cases, and which of them count.

The selection was fixed before the first run. A case counts if it needs nothing but a cluster and
asks what is wrong, or why. cases.json gives a reason for every other case.
"""

import subprocess
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from firstfault.settings import REPOSITORY

VERSION = "0.50.0"
SOURCE = "https://github.com/HolmesGPT/holmesgpt"
FOLDER = REPOSITORY / "data" / "holmesgpt"
FIXTURES = Path("source", "tests", "llm", "fixtures", "test_ask_holmes")


class Selection(BaseModel, frozen=True):
    chosen: tuple[str, ...]
    # Here, the answer's wording is graded too. HolmesGPT is told what matters, FirstFault isn't.
    graded_for_wording: frozenset[str]
    # Copies of chosen cases, for trying the match out before the freeze.
    trial: tuple[str, ...]
    left_out: dict[str, tuple[str, ...]]


class Case(BaseModel, frozen=True):
    name: str
    folder: Path
    question: str
    expected: tuple[str, ...]
    setup: str
    cleanup: str
    # HolmesGPT's tools, where this case wants other ones than the rest.
    toolsets: dict[str, Any] = {}


def load_selection() -> Selection:
    return Selection.model_validate_json(Path(__file__).with_name("cases.json").read_text("utf-8"))


def load_case(name: str, root: Path = FOLDER) -> Case:
    folder = root / FIXTURES / name
    raw = yaml.safe_load((folder / "test_case.yaml").read_text("utf-8"))
    expected = raw["expected_output"]
    special = folder / "toolsets.yaml"
    toolsets = yaml.safe_load(special.read_text("utf-8")) if special.exists() else {}
    return Case(
        name=name,
        folder=folder,
        question=raw["user_prompt"],
        expected=(expected,) if isinstance(expected, str) else expected,
        setup=raw["before_test"],
        cleanup=raw["after_test"],
        toolsets=toolsets.get("toolsets", {}),
    )


def download_cases(root: Path = FOLDER) -> None:
    """Get HolmesGPT's source, and check that the selection covers all of its cases."""
    target = root / "source"
    if not target.exists():
        command = ["git", "clone", "--quiet", "--depth", "1", "--branch", VERSION, SOURCE]
        subprocess.run([*command, str(target)], check=True)
    selection = load_selection()
    known = {*selection.chosen, *selection.trial, *sum(selection.left_out.values(), ())}
    found = {folder.name for folder in (root / FIXTURES).iterdir()}
    if known != found:
        raise RuntimeError(f"cases.json doesn't match: {sorted(known ^ found)}")
