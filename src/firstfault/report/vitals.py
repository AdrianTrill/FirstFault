"""Reads what was measured about an entity while an incident unfolded, for the website's replay."""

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
EVENTS = f"""
    SELECT DISTINCT date_trunc('minute', time) AS minute FROM events
    WHERE {OWN.format("name")} ORDER BY minute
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

    measure: Literal["p95 latency", "CPU"]
    points: Points
    # When it first rose above twice of anything measured before the fault began.
    jumped: datetime | None


class Vitals(BaseModel):
    signal: Signal | None
    # Every minute with an event about the entity.
    events: list[datetime]
    first_warning: datetime | None


def read_vitals(
    connection: duckdb.DuckDBPyConnection, entity: str, began: datetime | None
) -> Vitals:
    _, kind, name = entity.split("/", 2)
    own = {"name": name, "suffix": SUFFIXES.get(kind, RUN)}
    [(first_warning,)] = connection.execute(FIRST_WARNING, own).fetchall()
    return Vitals(
        signal=_signal(connection, own, began),
        events=[minute for (minute,) in connection.execute(EVENTS, own).fetchall()],
        first_warning=first_warning,
    )


def _signal(
    connection: duckdb.DuckDBPyConnection, own: dict[str, Any], began: datetime | None
) -> Signal | None:
    """Prefer latency. A service that is no longer called has none, so its CPU has to tell."""
    latency: Points = connection.execute(LATENCY, {"name": own["name"]}).fetchall()
    cpu: Points = connection.execute(CPU, own).fetchall()
    if latency and (not cpu or cpu[-1][0] - latency[-1][0] < STILL_CALLED):
        return Signal(measure="p95 latency", points=latency, jumped=_jumped(latency, began))
    return Signal(measure="CPU", points=cpu, jumped=_jumped(cpu, began)) if cpu else None


def _jumped(points: Points, began: datetime | None) -> datetime | None:
    before = [value for time, value in points if began and time < began]
    if not before:
        return None
    return next((time for time, value in points if value > 2 * max(before)), None)
