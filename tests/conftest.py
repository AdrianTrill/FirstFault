"""Made-up incidents. Tests never use benchmark data."""

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from cluster import Cluster
from firstfault.data.download import Incident
from firstfault.data.load import load_incident
from firstfault.sandbox.database import open_locked
from shop import write_shop

SECRET = "planted-answer"
EVIDENCE = "planted-evidence"

ALLOWED_FILES = [
    "alerts/a.json",
    "alerts_in_alerting_state_1.json",
    "k8s_events_raw.tsv",
    "k8s_objects_raw.tsv",
    "metrics/cpu.tsv",
    "otel_logs_raw.tsv",
    "otel_traces_raw.tsv",
]
FORBIDDEN_FILES = [
    "alerts/ground_truth.yaml",
    "assertion.json",
    "data.jsonl",
    "ground_truth.yaml",
    "metrics/ground_truth.yaml",
    "status.json",
]


@pytest.fixture(scope="session")
def incident(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """An incident folder with answers planted beside the files an agent may see."""
    folder = tmp_path_factory.mktemp("incident")
    for name, text in [
        *((name, EVIDENCE) for name in ALLOWED_FILES),
        *((name, SECRET) for name in FORBIDDEN_FILES),
    ]:
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
    return folder


@pytest.fixture(scope="session")
def shop(tmp_path_factory: pytest.TempPathFactory) -> Incident:
    """The made-up shop outage, for tests that need an incident with a story."""
    folder = tmp_path_factory.mktemp("shop")
    return Incident(snapshot=write_shop(folder, "nested"), databases=folder / "databases")


@pytest.fixture
def shop_db(shop: Incident) -> Iterator[duckdb.DuckDBPyConnection]:
    with open_locked(load_incident(shop.snapshot, shop.databases)) as connection:
        yield connection


@pytest.fixture
def cluster(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Cluster:
    """A made-up cluster that kubectl then shows."""
    made_up = Cluster(tmp_path / "bin")
    monkeypatch.setenv("PATH", made_up.path())
    return made_up
