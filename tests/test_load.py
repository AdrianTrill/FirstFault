from pathlib import Path
from typing import Any

import duckdb
import pytest

from firstfault.data.load import load_incident
from shop import POD, Layout, write_shop

QUERIES = {
    "alerts": "SELECT name, severity, namespace, subject, started, last_seen FROM alerts",
    "events": "SELECT time, type, reason, namespace, kind, name, message FROM events",
    "objects": "SELECT kind, namespace, name, seen_at FROM objects",
    "changes": "SELECT time, action, kind, name, field, old_value, new_value FROM changes",
    "logs": "SELECT time, service, namespace, pod, severity, body FROM logs",
    "spans": "SELECT time, trace_id, span_id, parent_span_id, service, name, duration_ms, status "
    "FROM spans",
    "service_health": "SELECT time, calls, errors, error_share, p95_ms FROM service_health",
}


def load(folder: Path, layout: Layout) -> dict[str, list[Any]]:
    return read(load_incident(write_shop(folder, layout), folder / "databases"))


def read(database: Path) -> dict[str, list[Any]]:
    with duckdb.connect(str(database), read_only=True) as connection:
        return {
            table: [
                tuple(str(value) for value in row)
                for row in connection.execute(f"{query} ORDER BY row_id").fetchall()
            ]
            for table, query in QUERIES.items()
        }


@pytest.fixture(scope="module")
def tables(tmp_path_factory: pytest.TempPathFactory) -> dict[str, list[Any]]:
    return load(tmp_path_factory.mktemp("nested"), "nested")


def test_both_file_layouts_load_into_the_same_tables(
    tables: dict[str, list[Any]], tmp_path: Path
) -> None:
    assert load(tmp_path, "flat") == tables


def test_a_citation_means_the_same_row_whatever_the_order_of_the_file(
    tables: dict[str, list[Any]], tmp_path: Path
) -> None:
    incident = write_shop(tmp_path, "nested")
    for path in incident.rglob("*.tsv"):
        header, *rows = path.read_text().splitlines()
        path.write_text("\n".join([header, *reversed(rows), ""]))

    loaded = read(load_incident(incident, tmp_path / "databases"))

    numbered = ("alerts", "changes", "events", "objects", "service_health")
    assert {name: loaded[name] for name in numbered} == {name: tables[name] for name in numbered}


def test_broken_rows_and_empty_files_are_skipped(
    tables: dict[str, list[Any]], tmp_path: Path
) -> None:
    """The final test runs unattended, so odd files must not stop it."""
    incident = write_shop(tmp_path, "nested")
    for name in ("k8s_objects_raw.tsv", "k8s_events_raw.tsv"):
        with (incident / name).open("a") as file:
            file.write("2025-01-01 10:12:00\tnot JSON\r\n")
    for name in ("otel_logs_raw.tsv", "otel_traces_raw.tsv"):
        header, *_ = (incident / name).read_text().splitlines()
        (incident / name).write_text(f"{header}\r\n")

    loaded = read(load_incident(incident, tmp_path / "databases"))

    assert (loaded["logs"], loaded["spans"]) == ([], [])
    assert {**loaded, "logs": 0, "spans": 0} == {**tables, "logs": 0, "spans": 0}


def test_the_breaking_change_is_found(tables: dict[str, list[Any]]) -> None:
    [(time, action, kind, name, field, old_value, new_value), restart] = tables["changes"]

    assert (time, action, kind, name) == ("2025-01-01 10:05:00", "updated", "Deployment", "payment")
    assert field == "spec.template.spec.containers[payment].env[BANK_ADDR].value"
    assert (old_value, new_value) == ("http://bank:8080", "http://bank:1")
    assert restart[:4] == ("2025-01-01 10:05:02", "updated", "Deployment", "web")


def test_counters_become_calls_and_errors_per_minute(tables: dict[str, list[Any]]) -> None:
    health = {time[11:16]: values for time, *values in tables["service_health"]}

    assert health["10:05"] == ["60", "0", "0.0", "100.0"]
    assert health["10:06"] == ["60", "30", "0.5", "100.0"]
    assert health["10:11"] == ["60", "30", "0.5", "100.0"]


def test_alerts_become_one_row_each_about_the_right_object(tables: dict[str, list[Any]]) -> None:
    subjects = {
        name: (subject, last_seen) for name, _, _, subject, _, last_seen in tables["alerts"]
    }

    assert subjects == {
        "Watchdog": ("", "2025-01-01 10:09:00"),
        "CertificateExpiry": ("", "2025-01-01 10:09:00"),
        "ErrorRate": ("payment", "2025-01-01 10:09:00"),
        "Replicas": ("payment", "2025-01-01 10:09:00"),
    }


def test_logs_keep_tabs_and_their_pod(tables: dict[str, list[Any]]) -> None:
    [(_, _, namespace, pod, _, body)] = tables["logs"]

    assert (namespace, pod) == ("shop", POD)
    assert body == "Could not reach http://bank:1:\tconnection refused"
