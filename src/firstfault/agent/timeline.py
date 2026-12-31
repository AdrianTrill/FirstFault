"""Puts changes, alerts, events and service failures on one timeline, without a model."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from statistics import mean
from typing import Any

import duckdb
from pydantic import BaseModel

TOGETHER = timedelta(minutes=1)
MINIMUM_SIDE = 3
BULK = 4
CELL = 220

COVERAGE = """
    SELECT 'alerts', min(started), max(last_seen), count(*) FROM alerts
    UNION ALL SELECT 'events', min(time), max(time), count(*) FROM events
    UNION ALL SELECT 'objects', min(seen_at), max(seen_at), count(*) FROM objects
    UNION ALL SELECT 'changes', min(time), max(time), count(*) FROM changes
    UNION ALL SELECT 'logs', min(time), max(time), count(*) FROM logs
    UNION ALL SELECT 'spans', min(time), max(time), count(*) FROM spans
    UNION ALL SELECT 'metrics', min(time), max(time), count(*) FROM metrics
    UNION ALL SELECT 'service_health', min(time), max(time), count(*) FROM service_health
"""
# Severity "none" marks alerts that only test the alerting system itself.
ALERTS = """
    SELECT min(started), max(last_seen), count(*), min(row_id), name, namespace, subject,
        any_value(description)
    FROM alerts WHERE severity <> 'none' GROUP BY name, namespace, subject
"""
# Warnings, plus everything about kinds that have no recorded object, such as custom resources.
EVENTS = """
    SELECT min(time), max(time), sum(count), min(row_id), namespace, kind,
        regexp_replace(name, '(-[a-z0-9]{8,10})?-[a-z0-9]{5}$', '') AS base, reason,
        any_value(message)
    FROM events
    WHERE type = 'Warning' OR kind NOT IN (SELECT DISTINCT kind FROM objects)
    GROUP BY namespace, kind, base, reason
"""
# Lines that report a problem. Without a severity, their words have to say so.
REPORTS_PROBLEM = """
    upper(patterns.severity) IN ('ERROR', 'FATAL', 'PANIC') OR patterns.status >= 500
    OR (patterns.severity = '' AND regexp_matches(patterns.pattern,
        '(?i)exception|refused|denied|time(d )?out|failed|cannot|can''t|unable|not found'))
"""
PROBLEMS = f"""
    SELECT patterns.first, patterns.last, patterns.lines, patterns.example, patterns.namespace,
        patterns.service, logs.body, patterns.total
    FROM (SELECT *, sum(lines) OVER (PARTITION BY namespace, service) AS total FROM log_patterns)
        AS patterns JOIN logs ON logs.row_id = patterns.example
    WHERE {REPORTS_PROBLEM}
    QUALIFY row_number() OVER (
        PARTITION BY patterns.namespace, patterns.service ORDER BY patterns.lines DESC, example
    ) <= 4
"""
MOST_PROBLEMS = 40
LOG_CELL = 500


class Entry(BaseModel, frozen=True):
    """One line of the timeline. `ref` is the row that proves it, such as changes:12."""

    start: datetime
    end: datetime | None = None
    source: str
    ref: str
    text: str


def collect_entries(connection: duckdb.DuckDBPyConnection) -> list[Entry]:
    entries = [
        *_changes(connection),
        *_alerts(connection),
        *_events(connection),
        *health_entries(connection),
    ]
    return sorted(entries, key=lambda entry: entry.start)


def build_timeline(connection: duckdb.DuckDBPyConnection, *, with_logs: bool = False) -> str:
    coverage = connection.execute(COVERAGE).fetchall()
    recording_start = min(
        (start for name, start, *_ in coverage if start and name in ("metrics", "logs")),
        default=datetime.min,
    )
    entries = collect_entries(connection)
    if with_logs:
        entries = sorted([*entries, *problem_entries(connection)], key=lambda entry: entry.start)
    early = [e for e in entries if e.start < recording_start + timedelta(minutes=1)]
    later = [e for e in entries if e.start >= recording_start + timedelta(minutes=1)]
    return "\n".join(
        [
            "WHAT EACH TABLE COVERS (times are UTC)",
            *(f"{name}: {span(start, end)}, {rows} rows" for name, start, end, rows in coverage),
            "",
            "ALREADY PRESENT WHEN THE RECORDING BEGAN",
            *(line(entry) for entry in early),
            "",
            "TIMELINE",
            *(line(entry) for entry in later),
        ]
    )


def _changes(connection: duckdb.DuckDBPyConnection) -> list[Entry]:
    """List edits one by one, and objects created together in one line per namespace."""
    rows = connection.execute("""
        SELECT time, row_id, action, kind, namespace, name, field, old_value, new_value
        FROM changes ORDER BY row_id""").fetchall()
    entries = edit_entries(connection)
    created: dict[tuple[str, datetime], list[tuple[datetime, int, str]]] = {}
    for time, row_id, action, kind, namespace, name, _, _, new in rows:
        if action == "created":
            window = time.replace(minute=time.minute // 5 * 5, second=0, microsecond=0)
            text = f"{_entity(namespace, kind, name)} created: {shorten(new)}"
            created.setdefault((namespace, window), []).append((time, row_id, text))
    for (namespace, _), group in created.items():
        if len(group) < BULK:
            entries += [
                Entry(start=time, source="change", ref=f"changes:{row_id}", text=text)
                for time, row_id, text in group
            ]
            continue
        names = ", ".join(text.split(" created")[0].split("/", 1)[1] for *_, text in group)
        entries.append(
            Entry(
                start=group[0][0],
                end=group[-1][0],
                source="change",
                ref=f"changes:{group[0][1]}",
                text=f"{len(group)} objects created in {namespace or 'the cluster'}: "
                f"{shorten(names)}",
            )
        )
    return entries


def edit_entries(connection: duckdb.DuckDBPyConnection) -> list[Entry]:
    edits = connection.execute("""
        SELECT time, row_id, action, kind, namespace, name, field, old_value, new_value
        FROM changes WHERE action <> 'created' ORDER BY row_id""").fetchall()
    return [
        Entry(
            start=time,
            source="change",
            ref=f"changes:{row_id}",
            text=f"{_entity(namespace, kind, name)} "
            f"{f'was deleted, {old}' if action == 'deleted' else edit_text(field, old, new)}"
            f"{_company(time, edits)}",
        )
        for time, row_id, action, kind, namespace, name, field, old, new in edits
    ]


def edit_text(field: str, old: str, new: str) -> str:
    """Name restarts for what they are, because Kubernetes records them as an annotation."""
    if not field:
        return f"was {new}"
    if field.endswith("kubectl.kubernetes.io/restartedAt"):
        return "was restarted"
    return f"{field}: {shorten(old)} -> {shorten(new)}"


def _company(time: datetime, edits: Sequence[tuple[Any, ...]]) -> str:
    """Point out the other objects that were edited within a minute of this one."""
    near = [row for row in edits if abs(row[0] - time) <= TOGETHER]
    names = {_entity(namespace, kind, name) for _, _, _, kind, namespace, name, *_ in near}
    if len(names) == 1:
        return ""
    return f" (one of {len(near)} edits to {len(names)} objects made within a minute)"


def _alerts(connection: duckdb.DuckDBPyConnection) -> list[Entry]:
    return [
        Entry(
            start=start,
            end=end,
            source="alert",
            ref=f"alerts:{row_id}",
            text=f"{name} on {'/'.join(filter(None, [namespace, subject])) or 'the cluster'}"
            f"{f' ({count} times)' if count > 1 else ''}: {shorten(description)}",
        )
        for start, end, count, row_id, name, namespace, subject, description in connection.execute(
            ALERTS
        ).fetchall()
        if start
    ]


def _events(connection: duckdb.DuckDBPyConnection) -> list[Entry]:
    return [
        Entry(
            start=start,
            end=end,
            source="event",
            ref=f"events:{row_id}",
            text=f"{_entity(namespace, kind, name)} {reason} ({count} times): {shorten(message)}",
        )
        for start, end, count, row_id, namespace, kind, name, reason, message in connection.execute(
            EVENTS
        ).fetchall()
    ]


def problem_entries(connection: duckdb.DuckDBPyConnection, *, newest: bool = False) -> list[Entry]:
    """Point at the kinds of errors in the logs, even if there is one among very many lines."""
    order = "patterns.first DESC" if newest else "patterns.first"
    return [
        Entry(
            start=first,
            end=last,
            source="log",
            ref=f"logs:{example}",
            text=f"{namespace}/{service} wrote {count:,} of its {total:,} lines like this: "
            f"{shorten(body, LOG_CELL)}",
        )
        for first, last, count, example, namespace, service, body, total in connection.execute(
            f"{PROBLEMS} ORDER BY {order}, example LIMIT {MOST_PROBLEMS}"
        ).fetchall()
        if first
    ]


def count_problems(connection: duckdb.DuckDBPyConnection) -> int:
    """Count all kinds of errors in the logs, also those that are too many to be listed."""
    query = f"SELECT count(*) FROM log_patterns AS patterns WHERE {REPORTS_PROBLEM}"
    [(count,)] = connection.execute(query).fetchall()
    return int(count)


def health_entries(connection: duckdb.DuckDBPyConnection) -> list[Entry]:
    """Find the minute in which each service's errors, latency or traffic shifted the most."""
    rows = connection.execute("""
        SELECT service, time, row_id, calls, coalesce(error_share, 0), p95_ms
        FROM service_health WHERE calls > 0 ORDER BY service, time""").fetchall()
    entries = []
    for service in dict.fromkeys(row[0] for row in rows):
        own = [row for row in rows if row[0] == service]
        errors = [float(row[4]) for row in own]
        shift = _biggest_shift(errors)
        if shift and abs(mean(errors[shift:]) - mean(errors[:shift])) >= 0.05:
            text = f"errors {mean(errors[:shift]):.0%} -> {mean(errors[shift:]):.0%}"
            entries.append((own[shift], f"{service} {text} of calls"))
        elif mean(errors) >= 0.05:
            entries.append((own[0], f"{service} errors at {mean(errors):.0%} of calls throughout"))
        latency = [float(row[5]) if row[5] is not None else 20_000.0 for row in own]
        shift = _biggest_shift(latency)
        if shift:
            before, after = mean(latency[:shift]), mean(latency[shift:])
            if max(before, after) >= 100 and max(before, after) >= 2 * min(before, after):
                entries.append((own[shift], f"{service} p95 {before:.0f} -> {after:.0f} ms"))
        calls = [float(row[3]) for row in own]
        shift = _biggest_shift(calls)
        if shift:
            before, after = mean(calls[:shift]), mean(calls[shift:])
            if max(before, after) >= 2 * min(before, after):
                entries.append(
                    (own[shift], f"{service} calls {before:.0f} -> {after:.0f} a minute")
                )
    return [
        Entry(start=row[1], source="health", ref=f"service_health:{row[2]}", text=text)
        for row, text in entries
    ]


def _biggest_shift(values: Sequence[float]) -> int | None:
    """Return where to split the series so that the two averages differ the most."""
    splits = range(MINIMUM_SIDE, len(values) - MINIMUM_SIDE + 1)
    return max(splits, key=lambda i: abs(mean(values[i:]) - mean(values[:i])), default=None)


def _entity(namespace: str, kind: str, name: str) -> str:
    return f"{namespace or 'cluster'}/{kind}/{name}"


def shorten(text: str, length: int = CELL) -> str:
    text = " ".join(text.split())
    return text if len(text) <= length else f"{text[:length]}..."


def span(start: datetime | None, end: datetime | None) -> str:
    return f"{start:%Y-%m-%d %H:%M} to {end:%H:%M}" if start and end else "no rows"


def line(entry: Entry, now: datetime | None = None) -> str:
    until = f"-{entry.end:%H:%M:%S}" if entry.end and entry.end != entry.start else ""
    return f"{clock(entry.start, now)}{until} [{entry.ref}] {entry.source}: {entry.text}"


def clock(time: datetime, now: datetime | None = None) -> str:
    """Name the day too, if it isn't today."""
    another_day = now is not None and time.date() != now.date()
    return f"{time:%Y-%m-%d %H:%M:%S}" if another_day else f"{time:%H:%M:%S}"
