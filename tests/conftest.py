"""A made-up incident. Tests never use benchmark data."""

from pathlib import Path

import pytest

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
