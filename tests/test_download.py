import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from huggingface_hub.utils._paths import filter_repo_objects

from firstfault.data import download as download_module
from firstfault.data.download import (
    DataFolder,
    LockedIncidentError,
    download_incidents,
    is_frozen,
)

SNAPSHOT = [
    "sre/Scenario-1/alerts/a.json",
    "sre/Scenario-1/alerts_in_alerting_state_1.json",
    "sre/Scenario-1/k8s_events_raw.tsv",
    "sre/Scenario-1/k8s_objects_raw.tsv",
    "sre/Scenario-1/metrics/m.tsv",
    "sre/Scenario-1/otel_logs_raw.tsv",
    "sre/Scenario-1/otel_traces_raw.tsv",
]
ANSWER = "sre/Scenario-1/ground_truth.yaml"
OFF_LIMITS = [
    "sre/data.jsonl",
    "sre/Scenario-1/assertion.json",
    "sre/Scenario-1/status.json",
    "sre/Scenario-1/alerts/ground_truth.yaml",
    "sre/Scenario-102/alerts/a.json",
    "sre/Scenario-102/ground_truth.yaml",
]

type Fetched = dict[Path, list[str]]


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> Fetched:
    """Apply Hugging Face's own pattern filter to a made-up repository instead of downloading."""
    files: Fetched = {}

    def fake_download(
        _dataset: str, *, allow_patterns: list[str], local_dir: Path, **_: str
    ) -> None:
        repository = [*SNAPSHOT, ANSWER, *OFF_LIMITS]
        matches = filter_repo_objects(repository, allow_patterns=allow_patterns)
        files.setdefault(local_dir, []).extend(matches)

    monkeypatch.setattr(download_module, "snapshot_download", fake_download)
    return files


def test_answers_and_snapshots_are_fetched_into_separate_folders(
    fetched: Fetched, tmp_path: Path
) -> None:
    folder = DataFolder(tmp_path)

    download_incidents(["Scenario-1"], folder)

    assert sorted(fetched[folder.snapshots]) == SNAPSHOT
    assert fetched[folder.answers] == [ANSWER]


@pytest.mark.parametrize("frozen", [False, True])
def test_locked_incidents_are_refused_until_the_freeze(
    frozen: bool, fetched: Fetched, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(download_module, "is_frozen", lambda _: frozen)

    if frozen:
        download_incidents(["Scenario-1", "Scenario-2"], DataFolder(tmp_path))
        assert fetched
    else:
        with pytest.raises(LockedIncidentError):
            download_incidents(["Scenario-1", "Scenario-2"], DataFolder(tmp_path))
        assert not fetched


@pytest.fixture
def git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]

    def run(*arguments: str) -> None:
        subprocess.run(
            ["git", *identity, *arguments], cwd=tmp_path, check=True, capture_output=True
        )

    return run


def test_frozen_means_tagged_and_unchanged_since(git: Callable[..., None], tmp_path: Path) -> None:
    code = tmp_path / "src" / "agent.py"
    code.parent.mkdir()
    code.write_text("PROMPT = 'first'\n")
    git("init")
    git("add", ".")
    git("commit", "-m", "First version")
    assert not is_frozen(tmp_path)

    git("tag", "frozen")
    assert is_frozen(tmp_path)

    code.write_text("PROMPT = 'tuned after the freeze'\n")
    assert not is_frozen(tmp_path)

    git("commit", "-am", "Second version")
    git("tag", "frozen-second-test")
    assert is_frozen(tmp_path)
