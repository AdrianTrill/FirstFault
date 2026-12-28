"""Lists what changed after a fault began, in order of time and without a model."""

from datetime import datetime

import duckdb

from firstfault.agent.timeline import Entry

SHOWN = {"metric": 40, "log": 20, "call": 20}

# A series has moved once its 10-second averages stay outside their earlier range for 30 seconds.
# The range is widened by half, and by a tenth of the average for series that hardly vary.
MOVED_METRICS = """
WITH buckets AS (
    SELECT metric, time_bucket(INTERVAL 10 second, time, $fault) AS time, avg(value) AS value,
        min(row_id) AS row_id
    FROM metrics
    WHERE time BETWEEN $fault - INTERVAL 10 minute AND $fault + INTERVAL 10 minute
        AND NOT ends_with(metric, '_latency-50')
    GROUP BY ALL
), normal AS (
    SELECT metric, avg(value) AS mean, min(value) AS low, max(value) AS high,
        greatest((max(value) - min(value)) / 2, abs(avg(value)) / 10, 1e-9) AS margin
    FROM buckets WHERE time < $fault GROUP BY metric
), sides AS (
    SELECT metric, time, row_id, value, mean, low, high, margin,
        CASE WHEN value > high + margin THEN 1 WHEN value < low - margin THEN -1 ELSE 0 END AS side
    FROM buckets JOIN normal USING (metric) WHERE time >= $fault
), lasting AS (
    SELECT *, side <> 0 AND side = lead(side) OVER series AND side = lead(side, 2) OVER series
        AS starts
    FROM sides WINDOW series AS (PARTITION BY metric ORDER BY time)
), onsets AS (
    SELECT metric, min(time) AS onset FROM lasting WHERE starts GROUP BY metric
)
SELECT onset, arg_min(row_id, time), metric, any_value(mean), avg(value), any_value(low),
    any_value(high)
FROM lasting JOIN onsets USING (metric) WHERE time >= onset GROUP BY metric, onset
HAVING abs(avg(value) - any_value(mean)) >= any_value(margin)
ORDER BY abs(avg(value) - any_value(mean)) / any_value(margin) DESC, metric LIMIT $shown
"""
# Messages that differ only in numbers, ids and quoted values count as one.
IDS = r"\b[0-9a-f]{8}-[0-9a-f-]{27}\b|\b[0-9a-f]{12,}\b|@[0-9a-f]+\b|'[^']*'"
NEW_MESSAGES = r"""
WITH masked AS (
    SELECT row_id, time, service, body,
        left(regexp_replace(regexp_replace(body, $ids, '#', 'g'), '\d+', '#', 'g'), 160) AS shape
    FROM logs WHERE time BETWEEN $fault - INTERVAL 10 minute AND $fault + INTERVAL 10 minute
), counts AS (
    SELECT service, shape, count(*) FILTER (time < $fault) AS before,
        count(*) FILTER (time >= $fault) AS after,
        min(time) FILTER (time >= $fault) AS first,
        arg_min(row_id, time) FILTER (time >= $fault) AS row_id,
        arg_min(body, time) FILTER (time >= $fault) AS body
    FROM masked GROUP BY service, shape
)
SELECT first, row_id, service, before, after, body FROM counts
WHERE after >= 5 AND after >= 3 * before
ORDER BY regexp_matches(body, '(?i)error|exception|fail|refused|timeout|unavailable|panic') DESC,
    after DESC, service, shape LIMIT $shown
"""
CHANGED_CALLS = """
WITH operations AS (
    SELECT service, name, count(*) FILTER (time < $fault) AS calls_before,
        count(*) FILTER (time >= $fault) AS calls,
        count(*) FILTER (time < $fault AND status = 'Error') AS errors_before,
        count(*) FILTER (time >= $fault AND status = 'Error') AS errors,
        quantile_cont(duration_ms, 0.9) FILTER (time < $fault) AS p90_before,
        quantile_cont(duration_ms, 0.9) FILTER (time >= $fault) AS p90,
        coalesce(min(time) FILTER (time >= $fault AND status = 'Error'),
            min(time) FILTER (time >= $fault)) AS first,
        coalesce(arg_min(row_id, time) FILTER (time >= $fault AND status = 'Error'),
            arg_max(row_id, duration_ms) FILTER (time >= $fault)) AS row_id
    FROM spans WHERE time BETWEEN $fault - INTERVAL 10 minute AND $fault + INTERVAL 10 minute
    GROUP BY service, name
)
SELECT first, row_id, service, name, calls_before, calls, errors_before, errors, p90_before, p90
FROM operations
WHERE calls >= 10 AND calls_before >= 10
    AND (errors >= 3 + 2 * errors_before OR (p90 >= 5 AND p90 >= 1.5 * p90_before))
ORDER BY greatest(errors - errors_before, 0) / calls DESC, p90 / p90_before DESC, service, name
LIMIT $shown
"""


def collect_facts(connection: duckdb.DuckDBPyConnection, fault: datetime) -> list[Entry]:
    entries = [
        *_metrics(connection, fault),
        *_messages(connection, fault),
        *_calls(connection, fault),
    ]
    return sorted(entries, key=lambda entry: (entry.start, entry.ref))


def _metrics(connection: duckdb.DuckDBPyConnection, fault: datetime) -> list[Entry]:
    rows = connection.execute(MOVED_METRICS, {"fault": fault, "shown": SHOWN["metric"]}).fetchall()
    return [
        Entry(
            start=onset,
            source="metric",
            ref=f"metrics:{row_id}",
            text=f"{metric} {before:.4g} -> {after:.4g}, outside its earlier range of "
            f"{low:.4g} to {high:.4g}",
        )
        for onset, row_id, metric, before, after, low, high in rows
    ]


def _messages(connection: duckdb.DuckDBPyConnection, fault: datetime) -> list[Entry]:
    rows = connection.execute(
        NEW_MESSAGES, {"fault": fault, "shown": SHOWN["log"], "ids": IDS}
    ).fetchall()
    return [
        Entry(
            start=first,
            source="log",
            ref=f"logs:{row_id}",
            text=f"{service} logged this {after} times ({before} before): {' '.join(body.split())}",
        )
        for first, row_id, service, before, after, body in rows
    ]


def _calls(connection: duckdb.DuckDBPyConnection, fault: datetime) -> list[Entry]:
    rows = connection.execute(CHANGED_CALLS, {"fault": fault, "shown": SHOWN["call"]}).fetchall()
    return [
        Entry(
            start=first,
            source="call",
            ref=f"spans:{row_id}",
            text=f"{service} {name}: errors {errors_before} of {calls_before} -> {errors} of "
            f"{calls}, p90 {p90_before:.1f} -> {p90:.1f} ms",
        )
        for (
            first,
            row_id,
            service,
            name,
            calls_before,
            calls,
            errors_before,
            errors,
            p90_before,
            p90,
        ) in rows
    ]
