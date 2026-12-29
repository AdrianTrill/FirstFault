"""Downloads incidents from Hugging Face, keeping the answers apart from the snapshots."""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import snapshot_download

from firstfault.data.snapshot import SNAPSHOT_FILES
from firstfault.data.split import DATASET, REVISION, load_split
from firstfault.settings import REPOSITORY

# Every final test has its own tag, such as frozen or frozen-extra, made before its runs.
FREEZE_TAGS = "refs/tags/frozen*"


class LockedIncidentError(RuntimeError):
    """A locked incident was requested before the code was frozen."""


@dataclass(frozen=True)
class Incident:
    """What an agent may use: the allowed files, and a folder for databases built from them."""

    snapshot: Path
    databases: Path


@dataclass(frozen=True)
class DataFolder:
    root: Path = REPOSITORY / "data"

    @property
    def snapshots(self) -> Path:
        return self.root / "snapshots"

    @property
    def answers(self) -> Path:
        return self.root / "answers"

    def snapshot(self, incident: str) -> Path:
        return self.snapshots / "sre" / incident

    def incident(self, name: str) -> Incident:
        return Incident(self.snapshot(name), self.root / "databases")

    def answer(self, incident: str) -> Path:
        return self.answers / "sre" / incident / "ground_truth.yaml"


def download_incidents(incidents: Sequence[str], folder: DataFolder) -> None:
    """Fetch each snapshot before its answer, so an answer on disk means a complete snapshot."""
    if set(incidents) & set(load_split().locked) and not is_frozen(REPOSITORY):
        raise LockedIncidentError("Freeze and tag the code before downloading locked incidents")
    for incident in incidents:
        _fetch([f"sre/{incident}/{pattern}" for pattern in SNAPSHOT_FILES], folder.snapshots)
        _fetch([f"sre/{incident}/ground_truth.yaml"], folder.answers)


def is_frozen(repository: Path) -> bool:
    """True while src/ matches one of the freeze tags."""

    def git(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *arguments], cwd=repository, capture_output=True, encoding="utf-8"
        )

    tags = git("for-each-ref", "--format=%(refname)", FREEZE_TAGS).stdout.split()
    return any(git("diff", "--quiet", tag, "--", "src").returncode == 0 for tag in tags)


def _fetch(patterns: list[str], folder: Path) -> None:
    snapshot_download(
        DATASET,
        repo_type="dataset",
        revision=REVISION,
        allow_patterns=patterns,
        local_dir=folder,
    )
