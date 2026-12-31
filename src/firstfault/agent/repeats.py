"""Finds services that repeat their failed calls, because this can keep an overload going."""

from collections.abc import Iterator

import duckdb

from firstfault.agent.condition import LATEST, Trouble
from firstfault.agent.graph import WORKLOADS

# Fewer than this, or fewer than this for each request, happen in every application.
FEW, FOR_EACH_REQUEST = 10, 0.5
REPEATS = f"""
    WITH calls AS (
        SELECT service, name, time, row_id, trace_id || parent_span_id AS request,
            count(*) FILTER (status = 'Error') OVER (
                PARTITION BY trace_id, parent_span_id, service, name ORDER BY time, row_id
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) > 0 AS is_repeat
        FROM spans WHERE parent_span_id <> ''
    )
    SELECT service, name, count(*) / count(DISTINCT request),
        max_by(row_id, time) FILTER (is_repeat)
    FROM calls GROUP BY service, name
    HAVING count(*) FILTER (is_repeat)
        >= greatest({FEW}, {FOR_EACH_REQUEST} * count(DISTINCT request))
    ORDER BY service, name
"""


def find_repeats(connection: duckdb.DuckDBPyConnection) -> Iterator[Trouble]:
    workloads = {
        name: f"{namespace}/{kind}/{name}"
        for kind, namespace, name, *_ in connection.execute(LATEST).fetchall()
        if kind in WORKLOADS
    }
    for service, call, times, row_id in connection.execute(REPEATS).fetchall():
        yield Trouble(
            entity=workloads.get(service, f"service/{service}"),
            owner=None,
            ref=f"spans:{row_id}",
            text=f"repeats failed calls of {call}: {times:.1f} calls for each request",
        )
