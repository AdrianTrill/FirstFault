"""The split of the 40 public incidents into 12 for development and 28 locked for the final test.

Running this module rewrites split.json from the seed. The committed file is the source of truth.
"""

import random
from collections.abc import Iterable
from pathlib import Path

from huggingface_hub import HfApi
from huggingface_hub.hf_api import RepoFolder
from pydantic import BaseModel

DATASET = "ArtificialAnalysis/ITBench-AA"
REVISION = "76df38a82288f75ba9e41dc8c515033332497473"
SEED = 42
DEVELOPMENT_SIZE = 12
SPLIT_FILE = Path(__file__).with_name("split.json")


class Split(BaseModel, frozen=True):
    dataset: str
    revision: str
    seed: int
    development: tuple[str, ...]
    locked: tuple[str, ...]


def make_split(incidents: Iterable[str]) -> Split:
    names = sorted(incidents)
    development = sorted(random.Random(SEED).sample(names, DEVELOPMENT_SIZE))
    return Split(
        dataset=DATASET,
        revision=REVISION,
        seed=SEED,
        development=tuple(development),
        locked=tuple(name for name in names if name not in development),
    )


def list_incidents() -> list[str]:
    """Read the incident folder names without downloading any file."""
    entries = HfApi().list_repo_tree(DATASET, "sre", repo_type="dataset", revision=REVISION)
    return [Path(entry.path).name for entry in entries if isinstance(entry, RepoFolder)]


def load_split() -> Split:
    return Split.model_validate_json(SPLIT_FILE.read_text("utf-8"))


if __name__ == "__main__":
    SPLIT_FILE.write_text(make_split(list_incidents()).model_dump_json(indent=2) + "\n", "utf-8")
