"""Derives what each container uses from Prometheus counters, which only ever grow."""

import duckdb

# Longer ago than this, much may have been different.
MINUTES = 5
CPU, PERIODS, THROTTLED, MEMORY = (
    "container_cpu_usage_seconds_total",
    "container_cpu_cfs_periods_total",
    "container_cpu_cfs_throttled_periods_total",
    "container_memory_working_set_bytes",
)
# A counter that appears later than the others has started at zero, together with its container.
CONTAINER_USAGE = f"""
CREATE TABLE container_usage AS
WITH samples AS (
    SELECT metric, namespace, pod, try_cast(tags AS JSON) ->> 'container' AS container, time,
        value, lag(value) OVER series AS before, lag(time) OVER series AS since,
        min(time) OVER () AS oldest, max(time) OVER () AS newest
    FROM metrics WHERE metric IN ('{CPU}', '{PERIODS}', '{THROTTLED}', '{MEMORY}')
    WINDOW series AS (PARTITION BY metric, pod, tags ORDER BY time)
), used AS (
    SELECT namespace, pod, container, max(time) AS time,
        sum(value - before) FILTER (metric = '{CPU}') / epoch(max(time) FILTER (metric = '{CPU}')
            - min(since) FILTER (metric = '{CPU}')) AS cores,
        sum(value - coalesce(before, 0)) FILTER (metric = '{THROTTLED}') / nullif(
            sum(value - coalesce(before, 0)) FILTER (metric = '{PERIODS}'), 0) AS throttled,
        max(value) FILTER (metric = '{MEMORY}') AS bytes
    FROM samples
    WHERE container NOT IN ('', 'POD') AND time > newest - INTERVAL {MINUTES} minute
        AND (before IS NOT NULL OR time > oldest)
    GROUP BY namespace, pod, container
)
SELECT row_number() OVER (ORDER BY namespace, pod, container) AS row_id, time, namespace, pod,
    container, round(1000 * cores)::BIGINT AS cpu_millicores,
    round(throttled, 2) AS throttled_share, round(bytes / 1048576)::BIGINT AS memory_mib
FROM used WHERE coalesce(cores, throttled, bytes) IS NOT NULL ORDER BY row_id
"""


def add_container_usage(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(CONTAINER_USAGE)
