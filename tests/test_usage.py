"""What containers use, worked out from counters that only grow."""

import json
from collections.abc import Iterator
from datetime import datetime, timedelta

import duckdb
import pytest

from firstfault.agent.usage import find_shortages, read_use
from firstfault.data.usage import CPU, MEMORY, PERIODS, THROTTLED, add_container_usage

NOON = datetime(2025, 1, 1, 12)
MEBIBYTE = 1024**2
# Samples in the order of time, one per minute. A missing one is None.
COUNTERS: dict[tuple[str, str], list[int | None]] = {
    ("web-a", CPU): [0, 6, 66, 126],
    ("web-b", CPU): [0, 6, 7, 8],
    ("web-c", CPU): [0, 6, 9, 12],
    ("db-0", CPU): [0, 60, 120, 180],
    ("db-1", CPU): [0, 0, 0, 0],
    # Its container started again, and so did the counter.
    ("job", CPU): [100, 160, 10, 70],
    # It started after the first sample, and was only slowed down before its own first one.
    ("job", PERIODS): [None, 100, 150, 200],
    ("job", THROTTLED): [None, 100, 100, 100],
    ("web-b", PERIODS): [0, 500, 1000, 1500],
    ("web-b", THROTTLED): [0, 50, 100, 150],
    ("web-c", MEMORY): [50 * MEBIBYTE, 97 * MEBIBYTE, 60 * MEBIBYTE, 60 * MEBIBYTE],
    ("gone", MEMORY): [99 * MEBIBYTE, 99 * MEBIBYTE, 99 * MEBIBYTE, 99 * MEBIBYTE],
}
OWNERS = {"web": "Deployment", "db": "StatefulSet", "job": "Job"}


@pytest.fixture
def connection() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as made_up:
        made_up.execute("""
            CREATE TABLE metrics (metric TEXT, namespace TEXT, pod TEXT, tags TEXT, time TIMESTAMP,
                value DOUBLE);
            CREATE TABLE objects (row_id INT, seen_at INT, kind TEXT, namespace TEXT, name TEXT,
                body TEXT)""")
        for (pod, metric), values in COUNTERS.items():
            for container in ("main", "POD"):
                for minute, value in enumerate(values):
                    if value is not None:
                        time = NOON + timedelta(minutes=minute)
                        row = [
                            metric,
                            "shop",
                            pod,
                            json.dumps({"container": container}),
                            time,
                            value,
                        ]
                        made_up.execute("INSERT INTO metrics VALUES (?, ?, ?, ?, ?, ?)", row)
        for number, pod in enumerate(sorted({pod for pod, _ in COUNTERS} - {"gone"})):
            name = pod.split("-")[0]
            owner = {"kind": OWNERS[name], "name": name, "uid": name}
            limits = {"cpu": "50m", "memory": "100Mi"}
            body = {
                "metadata": {"name": pod, "ownerReferences": [owner]},
                "spec": {"containers": [{"name": "main", "resources": {"limits": limits}}]},
            }
            row = [number, number, "Pod", "shop", pod, json.dumps(body)]
            made_up.execute("INSERT INTO objects VALUES (?, ?, ?, ?, ?, ?)", row)
        add_container_usage(made_up)
        yield made_up


def test_shortages_and_uneven_pods_are_found(connection: duckdb.DuckDBPyConnection) -> None:
    found = {trouble.entity: trouble.text for trouble in find_shortages(read_use(connection))}

    assert found == {
        "shop/Pod/job": "main is throttled in 50% of the time, because its CPU limit is 50m",
        "shop/Pod/web-a": "main uses 700m CPU, but in the other 2 pods only 44m to 67m",
        "shop/Pod/web-c": "main used 97 MiB of its memory limit of 100Mi",
    }


def test_the_use_of_a_container_is_described_with_its_limits(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    described = {use.pod: str(use).partition("] ")[2] for use in read_use(connection)}

    assert described["job"].startswith("main uses 722m CPU of at most 50m")
    assert described["web-b"] == "main uses 44m CPU of at most 50m, throttled in 10% of the time"
    assert described["web-c"] == "main uses 67m CPU of at most 50m, 97 MiB memory of at most 100Mi"
