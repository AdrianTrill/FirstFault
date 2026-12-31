"""Reads what was measured about an entity while an incident unfolded, to draw it in the replay."""

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any, Literal

import duckdb
from pydantic import BaseModel

# Kubernetes builds random names without vowels, so that they never form a word.
RANDOM = "[bcdfghjklmnpqrstvwxz2456789]"
# How it names the pods of a workload, and Chaos Mesh the runs of an experiment.
SUFFIXES = {"Deployment": f"-{RANDOM}{{8,10}}-{RANDOM}{{5}}", "StatefulSet": "-[0-9]+"}
RUN = f"-{RANDOM}{{5}}"
# True for the entity itself and for everything that belongs to it.
OWN = "regexp_full_match({}, regexp_escape($name) || '(' || $suffix || ')?')"
LATENCY = """
    SELECT time, p95_ms FROM service_health WHERE service = $name AND p95_ms IS NOT NULL
    ORDER BY time
"""
CPU = f"""
    SELECT time, round(max(value), 4) FROM metrics
    WHERE metric = 'node_namespace_pod_container:container_cpu_usage_seconds_total:sum_irate'
        AND {OWN.format("pod")}
    GROUP BY time ORDER BY time
"""
# Minutes without an error count as 0, but a service without any logs has no signal.
LOGGED_ERRORS = """
    SELECT minute, count(errors.row_id)::DOUBLE FROM (
        SELECT unnest(generate_series(
            date_trunc('minute', min(time)), max(time), INTERVAL 1 minute)) AS minute
        FROM logs HAVING count(*) FILTER (service = $name) > 0
    ) LEFT JOIN (
        SELECT row_id, date_trunc('minute', time) AS minute FROM logs
        WHERE service = $name AND upper(severity) IN ('ERROR', 'CRITICAL', 'FATAL', 'PANIC')
    ) AS errors USING (minute) GROUP BY minute ORDER BY minute
"""
EVENTS = f"""
    SELECT DISTINCT date_trunc('minute', time) AS minute FROM events
    WHERE {OWN.format("name")} ORDER BY minute
"""
EDITS = """
    SELECT DISTINCT time FROM changes
    WHERE action = 'updated'
        AND concat(coalesce(nullif(namespace, ''), 'cluster'), '/', kind, '/', name) = $entity
    ORDER BY time
"""
FIRST_WARNING = f"""
    SELECT min(time) FROM (
        SELECT started AS time FROM alerts WHERE severity <> 'none' AND {OWN.format("subject")}
        UNION ALL SELECT time FROM events WHERE type = 'Warning' AND {OWN.format("name")})
"""
# Metrics are recorded every 30 seconds, but latency only once a minute.
STILL_CALLED = timedelta(minutes=2)

type Points = list[tuple[datetime, float]]


class Signal(BaseModel):
    """One measurement of a service over the whole recording."""

    measure: Literal["p95 latency", "CPU", "errors logged"]
    points: Points
    # When it first rose above twice of anything measured before the fault began.
    jumped: datetime | None


class Vitals(BaseModel):
    signal: Signal | None
    # Every minute with an event about the entity.
    events: list[datetime]
    # Every time that someone changed it.
    edits: list[datetime]
    first_warning: datetime | None


def read_vitals(
    connection: duckdb.DuckDBPyConnection, entity: str, began: datetime | None
) -> Vitals:
    # A service that only appears in the traces has no namespace.
    *_, kind, name = entity.split("/")
    own = {"name": name, "suffix": SUFFIXES.get(kind, RUN)}
    [(first_warning,)] = connection.execute(FIRST_WARNING, own).fetchall()
    return Vitals(
        signal=next(_signals(connection, own, began), None),
        events=[minute for (minute,) in connection.execute(EVENTS, own).fetchall()],
        edits=[time for (time,) in connection.execute(EDITS, {"entity": entity}).fetchall()],
        first_warning=first_warning,
    )


def logged_errors_jumped(
    connection: duckdb.DuckDBPyConnection, service: str, began: datetime | None
) -> bool:
    points: Points = connection.execute(LOGGED_ERRORS, {"name": service}).fetchall()
    return _jumped(points, began) is not None


def _signals(
    connection: duckdb.DuckDBPyConnection, own: dict[str, Any], began: datetime | None
) -> Iterator[Signal]:
    """Give the most telling signal first. A cluster without Prometheus only has logs."""
    latency: Points = connection.execute(LATENCY, {"name": own["name"]}).fetchall()
    cpu: Points = connection.execute(CPU, own).fetchall()
    # A service that is no longer called has no latency, so its CPU has to tell.
    if latency and (not cpu or cpu[-1][0] - latency[-1][0] < STILL_CALLED):
        yield Signal(measure="p95 latency", points=latency, jumped=_jumped(latency, began))
    if cpu:
        yield Signal(measure="CPU", points=cpu, jumped=_jumped(cpu, began))
    errors: Points = connection.execute(LOGGED_ERRORS, {"name": own["name"]}).fetchall()
    if errors:
        yield Signal(measure="errors logged", points=errors, jumped=_jumped(errors, began))


def _jumped(points: Points, began: datetime | None) -> datetime | None:
    if began is None:
        return None
    # A minute that the fault began in is no longer a normal one.
    before = [value for time, value in points if time < began.replace(second=0, microsecond=0)]
    if not before:
        return None
    jump = next((time for time, value in points if value > 2 * max(before)), None)
    return max(jump, began) if jump else None
