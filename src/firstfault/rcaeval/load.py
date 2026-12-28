"""Loads one RCAEval case into the tables that FirstFault's tools know.

RCAEval records no Kubernetes objects, events or alerts, so those tables stay empty.
"""

from hashlib import sha256
from pathlib import Path

import duckdb

# The numbers of a series are averages over a second. Istio measures calls, errors and latency.
TABLES = """
CREATE TABLE logs AS
SELECT row_number() OVER () AS row_id, make_timestamp(timestamp::BIGINT // 1000) AS time,
    container_name AS service, coalesce({body}, '') AS body
FROM {logs};

CREATE TABLE spans AS
SELECT row_number() OVER () AS row_id, make_timestamp(startTime::BIGINT) AS time,
    traceID AS trace_id, spanID AS span_id, parentSpanID AS parent_span_id,
    serviceName AS service, operationName AS name, duration::DOUBLE / 1000 AS duration_ms,
    CASE
        WHEN statusCode IS NULL THEN ''
        WHEN statusCode::DOUBLE = 0 OR statusCode::DOUBLE BETWEEN 200 AND 399 THEN 'Ok'
        ELSE 'Error'
    END AS status, coalesce(statusCode, '') AS status_code
FROM {traces};

CREATE TABLE metrics AS
SELECT row_number() OVER (ORDER BY metric, time) AS row_id, * FROM (
    SELECT make_timestamp(moment::BIGINT * 1000000) AS time,
        regexp_extract(metric, '^(.*)_', 1) AS service, metric, try_cast(value AS DOUBLE) AS value
    FROM (UNPIVOT (SELECT * EXCLUDE (time), time AS moment FROM {metrics})
        ON COLUMNS(lambda name: name NOT IN ('moment', 'time.1')) INTO NAME metric VALUE value))
WHERE isfinite(value) ORDER BY row_id;

CREATE TABLE service_health AS
SELECT row_number() OVER (ORDER BY service, time) AS row_id, *,
    round(least(errors / nullif(calls, 0), 1), 4) AS error_share
FROM (
    SELECT service, time_bucket(INTERVAL 1 minute, time) AS time,
        round(60 * avg(value) FILTER (ends_with(metric, '_workload'))) AS calls,
        round(60 * coalesce(avg(value) FILTER (ends_with(metric, '_error')), 0)) AS errors,
        round(1000 * avg(value) FILTER (ends_with(metric, '_latency-90')), 1) AS p90_ms
    FROM metrics GROUP BY ALL)
WHERE calls IS NOT NULL ORDER BY row_id;

CREATE TABLE alerts (row_id BIGINT, severity TEXT, subject TEXT);
CREATE TABLE changes (row_id BIGINT);
CREATE TABLE events (row_id BIGINT, namespace TEXT, kind TEXT, name TEXT, message TEXT);
CREATE TABLE objects (row_id BIGINT, seen_at TIMESTAMP, kind TEXT, namespace TEXT, name TEXT,
    body TEXT);
"""


def load_case(case: Path, folder: Path) -> Path:
    """Build the case's database, or reuse the one this version of the code built before."""
    version = sha256(Path(__file__).read_bytes()).hexdigest()[:8]
    database = folder / f"{case.name}-{version}.duckdb"
    if database.exists():
        return database
    folder.mkdir(parents=True, exist_ok=True)
    unfinished = database.with_suffix(".unfinished")
    unfinished.unlink(missing_ok=True)
    with duckdb.connect(str(unfinished)) as connection:
        files = {name: _text(case / f"{name}.csv") for name in ("logs", "traces", "metrics")}
        columns = connection.execute(f"DESCRIBE SELECT * FROM {files['logs']}").fetchall()
        # Some cases keep an error's text apart from its message.
        split = "error" in [name for name, *_ in columns]
        body = "concat_ws(', error: ', message, error)" if split else "message"
        connection.execute(TABLES.format(**files, body=body))
    unfinished.rename(database)
    return database


def _text(path: Path) -> str:
    return (
        f"read_csv('{path}', header=true, all_varchar=true, delim=',', quote='\"', escape='\"', "
        "max_line_size=100000000)"
    )
