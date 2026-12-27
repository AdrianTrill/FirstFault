"""Derives calls, errors and p95 latency per service and minute from Prometheus counters."""

import duckdb

# Counters only grow, so what happened in a minute is the increase since the previous one. A
# series that appears later started at zero, and one that falls was reset by a restart.
SERVICE_HEALTH = """
CREATE TABLE service_health AS
WITH samples AS (
    SELECT service, metric, bucket_le, status, tags, time, sum(value) AS value
    FROM metrics WHERE service <> '' AND metric LIKE '%span_metrics%' GROUP BY ALL
), minutes AS (
    SELECT service, metric, bucket_le, status, tags, time_bucket(INTERVAL 1 minute, time) AS minute,
        max(value) AS value
    FROM samples GROUP BY ALL
), increases AS (
    SELECT service, metric, bucket_le, status, minute,
        CASE
            WHEN minute = (SELECT min(minute) FROM minutes) THEN 0
            WHEN value < lag(value, 1, 0) OVER series THEN value
            ELSE value - lag(value, 1, 0) OVER series
        END AS increase
    FROM minutes
    WINDOW series AS (PARTITION BY service, metric, bucket_le, status, tags ORDER BY minute)
), totals AS (
    SELECT service, minute,
        coalesce(sum(increase) FILTER (metric LIKE '%_bucket' AND bucket_le = '+Inf'), 0) AS calls,
        coalesce(sum(increase) FILTER (metric LIKE '%calls_total' AND status LIKE '%ERROR%'), 0)
            AS errors
    FROM increases GROUP BY service, minute
), buckets AS (
    SELECT service, minute, try_cast(bucket_le AS DOUBLE) AS up_to_ms, sum(increase) AS calls
    FROM increases WHERE metric LIKE '%_bucket' AND bucket_le <> '+Inf' GROUP BY ALL
), p95 AS (
    SELECT service, minute, min(up_to_ms) AS p95_ms
    FROM buckets JOIN totals USING (service, minute)
    WHERE totals.calls > 0 AND buckets.calls >= 0.95 * totals.calls GROUP BY service, minute
)
SELECT row_number() OVER (ORDER BY service, minute) AS row_id, minute AS time, service,
    calls::BIGINT AS calls, errors::BIGINT AS errors,
    round(least(errors / nullif(calls, 0), 1), 4) AS error_share, p95_ms
FROM totals LEFT JOIN p95 USING (service, minute) ORDER BY row_id
"""


def add_service_health(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(SERVICE_HEALTH)
