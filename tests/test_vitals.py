"""What the replay shows about each entity, read from a small made-up outage."""

from collections.abc import Iterator
from datetime import datetime

import duckdb
import pytest

from firstfault.report.vitals import logged_errors_jumped, read_vitals

CPU = "node_namespace_pod_container:container_cpu_usage_seconds_total:sum_irate"
BEGAN = datetime(2030, 1, 1, 12, 5)


def at(minute: int) -> datetime:
    return datetime(2030, 1, 1, 12, minute)


@pytest.fixture
def outage() -> Iterator[duckdb.DuckDBPyConnection]:
    """From 12:05 on, web gets slow, and api burns CPU until nobody can call it any more."""
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE service_health (service TEXT, time TIMESTAMP, p95_ms DOUBLE);
            CREATE TABLE metrics (metric TEXT, pod TEXT, time TIMESTAMP, value DOUBLE);
            CREATE TABLE events (type TEXT, name TEXT, time TIMESTAMP);
            CREATE TABLE changes (
                action TEXT, namespace TEXT, kind TEXT, name TEXT, time TIMESTAMP);
            CREATE TABLE logs (row_id BIGINT, service TEXT, severity TEXT, time TIMESTAMP);
            CREATE TABLE alerts (severity TEXT, subject TEXT, started TIMESTAMP)""")
        for minute in range(10):
            broken = minute >= 6
            health = [
                ("web", at(minute), 900 if broken else 100),
                ("api", at(minute), None if broken else 50),
            ]
            connection.executemany("INSERT INTO service_health VALUES (?, ?, ?)", health)
            cpu = [
                (CPU, "api-5d4f8c7b9f-x2x4z", at(minute), 0.5 if broken else 0.1),
                # The same pod also has a container that does nothing.
                (CPU, "api-5d4f8c7b9f-x2x4z", at(minute), 0),
                (CPU, "api-proxy-5d4f8c7b9f-x2x4z", at(minute), 7),
            ]
            connection.executemany("INSERT INTO metrics VALUES (?, ?, ?, ?)", cpu)
        connection.executemany(
            "INSERT INTO events VALUES (?, ?, ?)",
            [
                ("Normal", "stress-bcd24", at(5)),
                ("Normal", "stress-bcd24", at(5).replace(second=30)),
                ("Normal", "stress-xz579", at(6)),
                ("Normal", "stress-other", at(1)),
                ("Warning", "api-5d4f8c7b9f-x2x4z", at(7)),
            ],
        )
        connection.executemany(
            "INSERT INTO alerts VALUES (?, ?, ?)",
            [("none", "web", at(1)), ("warning", "web", at(8)), ("info", "api", at(9))],
        )
        connection.executemany(
            "INSERT INTO changes VALUES (?, ?, ?, ?, ?)",
            [
                ("created", "shop", "Deployment", "web", at(0)),
                ("updated", "shop", "Deployment", "web", at(5)),
                ("updated", "test", "Deployment", "web", at(3)),
            ],
        )
        connection.executemany(
            "INSERT INTO logs VALUES (?, ?, ?, ?)",
            [
                (1, "worker", "INFO", at(0)),
                (2, "worker", "error", at(5).replace(second=20)),
                (3, "worker", "ERROR", at(5).replace(second=40)),
                (4, "worker", "FATAL", at(7)),
                (5, "other", "INFO", at(8)),
            ],
        )
        yield connection


def test_a_service_shows_its_latency_and_when_it_jumped(
    outage: duckdb.DuckDBPyConnection,
) -> None:
    vitals = read_vitals(outage, "shop/Deployment/web", BEGAN)

    assert vitals.signal
    assert (vitals.signal.measure, vitals.signal.jumped) == ("p95 latency", at(6))
    assert vitals.signal.points[0] == (at(0), 100)
    assert vitals.first_warning == at(8)
    assert vitals.edits == [at(5)]


def test_a_service_that_is_no_longer_called_shows_the_cpu_of_its_own_pods(
    outage: duckdb.DuckDBPyConnection,
) -> None:
    vitals = read_vitals(outage, "shop/Deployment/api", BEGAN)

    assert vitals.signal
    assert (vitals.signal.measure, vitals.signal.jumped) == ("CPU", at(6))
    assert {value for _, value in vitals.signal.points} == {0.1, 0.5}
    assert (vitals.events, vitals.first_warning) == ([at(7)], at(7))


def test_an_experiment_has_events_from_its_runs_but_no_signal(
    outage: duckdb.DuckDBPyConnection,
) -> None:
    vitals = read_vitals(outage, "chaos-mesh/StressChaos/stress", BEGAN)

    assert (vitals.signal, vitals.events, vitals.first_warning) == (None, [at(5), at(6)], None)


def test_without_metrics_the_errors_in_the_logs_have_to_tell(
    outage: duckdb.DuckDBPyConnection,
) -> None:
    began = BEGAN.replace(second=10)

    signal = read_vitals(outage, "shop/Deployment/worker", began).signal

    assert signal
    assert (signal.measure, [int(value) for _, value in signal.points]) == (
        "errors logged",
        [0, 0, 0, 0, 0, 2, 0, 1, 0],
    )
    # The errors are counted by the minute, but none of them came before the fault.
    assert signal.jumped == began
    assert logged_errors_jumped(outage, "worker", began)
    assert not logged_errors_jumped(outage, "other", began)


def test_nothing_jumped_if_the_start_of_the_fault_is_unknown(
    outage: duckdb.DuckDBPyConnection,
) -> None:
    signal = read_vitals(outage, "shop/Deployment/web", None).signal

    assert signal
    assert signal.jumped is None


def test_a_service_that_only_the_traces_know_has_vitals_too(
    outage: duckdb.DuckDBPyConnection,
) -> None:
    assert read_vitals(outage, "service/web", BEGAN).signal
