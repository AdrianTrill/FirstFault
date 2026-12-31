"""Loads one incident into DuckDB, as nine tables whose rows can be cited by row_id.

A tenth one, log_patterns, only sums the logs up.

Rows are numbered in a complete order, so a citation means the same row in every rebuild.
"""

import json
import re
from collections.abc import Iterator
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from typing import Any

import duckdb

from firstfault.data import changes, health, patterns, usage
from firstfault.data.changes import Change, Version, find_changes
from firstfault.data.health import add_service_health
from firstfault.data.patterns import add_log_patterns
from firstfault.data.usage import add_container_usage

# What an alert is about, most specific first. A pod comes last, because alerts about other
# objects also carry the pod of the exporter that reported them.
ALERT_SUBJECTS = (
    "service_name",
    "deployment",
    "statefulset",
    "daemonset",
    "resourcequota",
    "horizontalpodautoscaler",
    "persistentvolumeclaim",
    "job_name",
    "node",
    "pod",
)
# When an event happened last. Some components write one that repeats as a series.
LAST_TIMES = ("series.lastObservedTime", "deprecatedLastTimestamp", "lastTimestamp", "eventTime")
FILE_TIME = re.compile(r"(\d{4}-\d{2}-\d{2})T(\d{2})[-:]?(\d{2})[-:]?(\d{2})")


def load_incident(incident: Path, folder: Path) -> Path:
    """Build the incident's database, or reuse the one this version of the code built before.

    It only appears under its final name when it is complete.
    """
    database = folder / f"{incident.name}-{_code_version()}.duckdb"
    if database.exists():
        return database
    folder.mkdir(parents=True, exist_ok=True)
    unfinished = database.with_suffix(".unfinished")
    unfinished.unlink(missing_ok=True)
    with duckdb.connect(str(unfinished)) as connection:
        _load_alerts(connection, incident)
        _load_events(connection, incident / "k8s_events_raw.tsv")
        _load_objects(connection, incident / "k8s_objects_raw.tsv")
        _load_logs(connection, incident / "otel_logs_raw.tsv")
        add_log_patterns(connection)
        _load_spans(connection, incident / "otel_traces_raw.tsv")
        _load_metrics(connection, incident / "metrics")
        add_service_health(connection)
        add_container_usage(connection)
        _load_changes(connection)
    unfinished.rename(database)
    return database


def _code_version() -> str:
    modules = (changes, health, patterns, usage)
    sources = [*(Path(module.__file__ or "") for module in modules), Path(__file__)]
    return sha256(b"".join(source.read_bytes() for source in sources)).hexdigest()[:8]


class _Raw:
    """A TSV file read as text. Columns are found by name in either naming style.

    Most incidents say ServiceName, others say service_name.
    """

    def __init__(self, connection: duckdb.DuckDBPyConnection, path: Path | str) -> None:
        self.source = (
            f"read_csv('{path}', delim='\t', header=true, all_varchar=true, quote='\"', "
            "escape='\"', max_line_size=100000000, union_by_name=true, filename=true)"
        )
        names = connection.execute(f"DESCRIBE SELECT * FROM {self.source}").fetchall()
        self._columns = {self._key(name): name for name, *_ in names}

    @staticmethod
    def _key(name: str) -> str:
        return name.replace("_", "").lower()

    def __contains__(self, name: str) -> bool:
        return self._key(name) in self._columns

    def text(self, *names: str) -> str:
        """SQL for the first of these columns that exists, or an empty string."""
        for name in names:
            if name in self:
                return f"""coalesce("{self._columns[self._key(name)]}", '')"""
        return "''"

    def time(self, name: str) -> str:
        return _timestamp(self.text(name))

    def json(self, column: str) -> str:
        """SQL that turns a Python dictionary held as text into JSON, wherever that works."""
        text = self.text(column)
        converted = f"replace({text}, '''', '\"')"
        return f"CASE WHEN json_valid({converted}) THEN {converted} ELSE {text} END"

    def attribute(self, column: str, key: str) -> str:
        """SQL for one value of a column holding a Python dictionary as text."""
        return f"""regexp_extract({self.text(column)}, '''{re.escape(key)}'': ''([^'']*)''', 1)"""


def _timestamp(sql: str) -> str:
    """Cut nanoseconds, which DuckDB's timestamps can't hold."""
    return f"try_cast(left(replace(rtrim({sql}, 'Z'), 'T', ' '), 26) AS TIMESTAMP)"


def _load_alerts(connection: duckdb.DuckDBPyConnection, incident: Path) -> None:
    """Turn the minute-by-minute alert files into one row per alert, with its start and end."""
    episodes: dict[str, list[Any]] = {}
    for path in sorted([*incident.glob("alerts/*.json"), *incident.glob("alerts_in_*.json")]):
        stamp = FILE_TIME.search(path.name)
        seen = "{} {}:{}:{}".format(*stamp.groups()) if stamp else None
        for alert in _find_alerts(json.loads(path.read_text())):
            labels = alert["labels"]
            started = alert.get("activeAt") or alert.get("startsAt") or seen
            key = json.dumps([labels, started], sort_keys=True)
            episode = episodes.setdefault(key, [labels, started, seen, alert])
            episode[2:] = [seen, alert]
    rows = [
        (
            labels.get("alertname", ""),
            labels.get("severity", ""),
            labels.get("namespace", ""),
            next((labels[key] for key in ALERT_SUBJECTS if labels.get(key)), ""),
            started,
            last_seen,
            (alert.get("annotations") or {}).get("description", ""),
            json.dumps(labels),
        )
        for labels, started, last_seen, alert in episodes.values()
    ]
    connection.execute("""
        CREATE TABLE raw_alerts (name TEXT, severity TEXT, namespace TEXT, subject TEXT,
            started TEXT, last_seen TEXT, description TEXT, labels TEXT)""")
    if rows:
        connection.executemany("INSERT INTO raw_alerts VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    connection.execute(f"""
        CREATE TABLE alerts AS SELECT row_number() OVER (ORDER BY started, name, labels) AS row_id,
            name, severity, namespace, subject, {_timestamp("started")} AS started,
            {_timestamp("last_seen")} AS last_seen, description, labels
        FROM raw_alerts ORDER BY row_id""")
    connection.execute("DROP TABLE raw_alerts")


def _find_alerts(node: Any) -> Iterator[dict[str, Any]]:
    """Find alerts at any depth, because some files wrap the list in other objects."""
    if isinstance(node, list):
        for item in node:
            yield from _find_alerts(item)
    elif isinstance(node, dict):
        if isinstance(node.get("labels"), dict) and "alertname" in node["labels"]:
            yield node
        else:
            for value in node.values():
                yield from _find_alerts(value)


def _load_events(connection: duckdb.DuckDBPyConnection, path: Path) -> None:
    raw = _Raw(connection, path)
    if "reason" in raw:
        select = f"""
            SELECT {raw.time("event_time")} AS event_time, {raw.time("timestamp")} AS recorded,
                try_cast({raw.text("event_count")} AS INTEGER) AS count,
                {raw.text("event_kind")} AS type, {raw.text("reason")} AS reason,
                {raw.text("object_namespace", "namespace")} AS namespace,
                {raw.text("object_kind")} AS kind, {raw.text("object_name")} AS name,
                {raw.text("message")} AS message, {raw.text("source_component")} AS source
            FROM {raw.source}"""
    else:

        def field(*paths: str) -> str:
            values = [f"json_extract_string(event, '$.{path}')" for path in paths]
            return f"coalesce({', '.join(values)}, '')"

        body = raw.text("Body")
        select = f"""
            SELECT {_timestamp(field(*LAST_TIMES))} AS event_time, recorded,
                try_cast({field("series.count", "deprecatedCount", "count")} AS INTEGER) AS count,
                {field("type")} AS type, {field("reason")} AS reason,
                {field("regarding.namespace", "involvedObject.namespace")} AS namespace,
                {field("regarding.kind", "involvedObject.kind")} AS kind,
                {field("regarding.name", "involvedObject.name")} AS name,
                {field("note", "message")} AS message,
                {field("deprecatedSource.component", "source.component", "reportingController")}
                    AS source
            FROM (SELECT coalesce(json_extract(body, '$.object'), body) AS event, recorded
                FROM (SELECT try_cast({body} AS JSON) AS body,
                    {raw.time("Timestamp")} AS recorded FROM {raw.source}))"""
    connection.execute(f"""
        CREATE TABLE events AS
        SELECT row_number() OVER (
            ORDER BY time, kind, name, reason, namespace, type, source, message, count
        ) AS row_id, * FROM (
            SELECT DISTINCT coalesce(event_time, recorded) AS time, coalesce(count, 1) AS count,
                type, reason, namespace, kind, name, message, source
            FROM ({select}) WHERE kind <> '') ORDER BY row_id""")


def _load_objects(connection: duckdb.DuckDBPyConnection, path: Path) -> None:
    """Keep one row per version of an object, with the time it was first seen."""
    raw = _Raw(connection, path)
    body = raw.text("Body")
    connection.execute(f"""
        CREATE TABLE objects AS
        SELECT row_number() OVER (ORDER BY kind, namespace, name, seen_at, body) AS row_id, * FROM (
            SELECT min(seen_at) AS seen_at, kind, namespace, name, body FROM (
                SELECT seen_at, coalesce(json_extract_string(object, '$.kind'), '') AS kind,
                    coalesce(json_extract_string(object, '$.metadata.namespace'), '') AS namespace,
                    coalesce(json_extract_string(object, '$.metadata.name'), '') AS name,
                    object::TEXT AS body
                FROM (SELECT coalesce(json_extract(body, '$.object'), body) AS object, seen_at
                    FROM (SELECT try_cast({body} AS JSON) AS body,
                        {raw.time("Timestamp")} AS seen_at FROM {raw.source}))
                WHERE object IS NOT NULL)
            GROUP BY kind, namespace, name, body) ORDER BY row_id""")


def _load_logs(connection: duckdb.DuckDBPyConnection, path: Path) -> None:
    raw = _Raw(connection, path)
    pod, namespace = (
        f"coalesce(nullif({raw.text(flat)}, ''), {raw.attribute('ResourceAttributes', key)})"
        for flat, key in (("k8s_pod_name", "k8s.pod.name"), ("k8s_namespace", "k8s.namespace.name"))
    )
    connection.execute(f"""
        CREATE TABLE logs AS SELECT row_number() OVER () AS row_id,
            {raw.time("Timestamp")} AS time, {raw.text("ServiceName")} AS service,
            {namespace} AS namespace, {pod} AS pod, {raw.text("SeverityText")} AS severity,
            {raw.text("Body")} AS body, {raw.text("TraceId")} AS trace_id,
            {raw.json("LogAttributes")} AS attributes
        FROM {raw.source}""")


def _load_spans(connection: duckdb.DuckDBPyConnection, path: Path) -> None:
    raw = _Raw(connection, path)
    connection.execute(f"""
        CREATE TABLE spans AS SELECT row_number() OVER () AS row_id,
            {raw.time("Timestamp")} AS time, {raw.text("TraceId")} AS trace_id,
            {raw.text("SpanId")} AS span_id, {raw.text("ParentSpanId")} AS parent_span_id,
            {raw.text("ServiceName")} AS service, {raw.text("SpanName")} AS name,
            {raw.text("SpanKind")} AS kind,
            try_cast({raw.text("Duration")} AS DOUBLE) / 1e6 AS duration_ms,
            {raw.text("StatusCode")} AS status, {raw.text("StatusMessage")} AS status_message,
            {raw.json("SpanAttributes")} AS attributes
        FROM {raw.source}""")


def _load_metrics(connection: duckdb.DuckDBPyConnection, folder: Path) -> None:
    """Drop the exact repeats, which make up more than half of the rows."""
    raw = _Raw(connection, folder / "*.tsv")
    connection.execute(f"""
        CREATE TABLE metrics AS
        SELECT row_number() OVER (
            ORDER BY metric, service, pod, time, status, bucket_le, tags, namespace, value
        ) AS row_id, * FROM (
            SELECT DISTINCT {raw.time("timestamp")} AS time, {raw.text("metric_name")} AS metric,
                {raw.text("pod_name")} AS pod, {raw.text("service_name")} AS service,
                {raw.text("namespace")} AS namespace,
                try_cast({raw.text("value")} AS DOUBLE) AS value,
                {raw.text("status_code")} AS status, {raw.text("bucket_le")} AS bucket_le,
                {raw.json("tags")} AS tags
            FROM {raw.source}) ORDER BY row_id""")


def _load_changes(connection: duckdb.DuckDBPyConnection) -> None:
    [start] = connection.execute("""
        SELECT strftime(coalesce(min(time), (SELECT min(time) FROM logs),
            (SELECT min(time) FROM events)), '%Y-%m-%d %H:%M:%S')
        FROM (SELECT min(time) AS time FROM spans UNION ALL SELECT min(time) FROM metrics)
        """).fetchone() or [None]
    rows = connection.execute("""
        SELECT kind, namespace, name, strftime(seen_at, '%Y-%m-%d %H:%M:%S'), body
        FROM objects ORDER BY row_id""").fetchall()
    found: list[Change] = []
    for _, group in groupby(rows, key=lambda row: row[:3]):
        versions = [Version(seen_at=seen or "", body=json.loads(body)) for *_, seen, body in group]
        found += find_changes(versions, recording_start=start or "")
    connection.execute("""
        CREATE TABLE changes (row_id BIGINT, time TIMESTAMP, action TEXT, kind TEXT, namespace TEXT,
            name TEXT, field TEXT, old_value TEXT, new_value TEXT)""")
    found.sort(key=lambda change: (change.time, change.kind, change.name, change.field))
    if found:
        connection.executemany(
            "INSERT INTO changes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(index, *change.model_dump().values()) for index, change in enumerate(found, 1)],
        )
