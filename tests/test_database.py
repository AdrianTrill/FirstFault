"""Proof that FirstFault's SQL reaches neither the answers nor the internet."""

from collections.abc import Iterator
from pathlib import Path

import duckdb
import numpy as np
import pytest

from firstfault.sandbox.database import open_locked

FILE_READS = [
    "SELECT * FROM read_text('{answer}')",
    "SELECT * FROM read_csv('{answer}', header = false)",
    "SELECT * FROM glob('{folder}/*')",
]
OTHER_ESCAPES = [
    "SELECT * FROM read_text('https://huggingface.co')",
    "INSTALL httpfs",
    "LOAD httpfs",
    "ATTACH '{folder}/other.duckdb'",
    "COPY logs TO '{folder}/copy.csv'",
    "SET enable_external_access = true",
    "SET lock_configuration = false",
    "SET allowed_paths = ['{answer}']",
    "INSERT INTO logs VALUES ('tampered')",
]


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "incident.duckdb"
    with duckdb.connect(str(path)) as connection:
        connection.execute("CREATE TABLE logs AS SELECT 'evidence' AS body")
    (tmp_path / "ground_truth.yaml").write_text("root_cause: true")
    return path


@pytest.fixture
def locked(database: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    with open_locked(database) as connection:
        yield connection


def fill(query: str, database: Path) -> str:
    return query.format(folder=database.parent, answer=database.parent / "ground_truth.yaml")


def test_incident_can_be_queried(locked: duckdb.DuckDBPyConnection) -> None:
    assert locked.execute("SELECT body FROM logs").fetchall() == [("evidence",)]


@pytest.mark.parametrize("query", [*FILE_READS, *OTHER_ESCAPES])
def test_escapes_are_blocked(query: str, locked: duckdb.DuckDBPyConnection, database: Path) -> None:
    with pytest.raises(duckdb.Error):
        locked.execute(fill(query, database))


@pytest.mark.parametrize("query", FILE_READS)
def test_read_only_alone_would_leak_the_answers(query: str, database: Path) -> None:
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.execute(fill(query, database)).fetchall()


def test_variables_of_the_calling_code_stay_hidden(database: Path) -> None:
    answers = {"root_cause": np.array([1])}
    query = "SELECT * FROM answers"

    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.execute(query).fetchall() == [(answers["root_cause"][0],)]
    with open_locked(database) as connection, pytest.raises(duckdb.CatalogException):
        connection.execute(query)
