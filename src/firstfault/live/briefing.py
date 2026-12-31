"""What the model reads before its first question about a cluster. Code works all of it out.

Most of a real cluster's history is noise. So what someone changed and what doesn't work now come
first, and everything that happened follows on one timeline.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime, timedelta
from itertools import chain, groupby, zip_longest
from typing import Any

import duckdb

from firstfault.agent.condition import Trouble, find_troubles
from firstfault.agent.describe import Reader
from firstfault.agent.graph import WORKLOADS, Graph
from firstfault.agent.timeline import (
    COVERAGE,
    Entry,
    edit_entries,
    health_entries,
    line,
    problem_entries,
    shorten,
    span,
)
from firstfault.agent.usage import find_shortages, read_use
from firstfault.data.patterns import VARIABLE

MOST_EDITS = 60
CLOSER_LOOKS = 5
LAST_EDITED = """
    SELECT namespace, kind, name FROM changes WHERE action = 'updated'
    GROUP BY ALL ORDER BY max(time) DESC
"""
MOST_ALIKE = 6
# Objects that come within this time of each other were created together.
PAUSE = timedelta(seconds=10)
FEW = 4
CREATED = """
    SELECT time, row_id, namespace, kind || '/' || name, new_value FROM changes
    WHERE action = 'created' ORDER BY namespace, time, row_id
"""
ALERTS = """
    SELECT min(started), max(last_seen), min(row_id), name, namespace, any_value(description),
        list(DISTINCT subject ORDER BY subject)
    FROM alerts WHERE severity <> 'none' GROUP BY name, namespace
"""
WARNINGS = f"""
    SELECT min(time), max(time), sum(count), max_by(row_id, time), namespace, kind, reason,
        max_by(message, time), list(DISTINCT name ORDER BY name)
    FROM events
    WHERE type = 'Warning' OR (kind NOT IN (SELECT DISTINCT kind FROM objects)
        AND kind NOT IN ('Lease', 'Endpoints', 'EndpointSlice'))
    GROUP BY namespace, kind, reason, regexp_replace(message, '{VARIABLE}', '#', 'g'),
        regexp_replace(name, '(-[a-z0-9]{{5,10}})?-[a-z0-9]{{5}}$', '')
"""
ALL_COVERAGE = f"""{COVERAGE}
    UNION ALL SELECT 'container_usage', min(time), max(time), count(*) FROM container_usage
"""
COUNT_WORKLOADS = """
    SELECT count(DISTINCT (kind, namespace, name)) FROM objects WHERE list_contains(?, kind)
"""


def write_briefing(connection: duckdb.DuckDBPyConnection, graph: Graph, problem: str) -> str:
    edits = edit_entries(connection)
    troubles = [*find_troubles(connection), *find_shortages(read_use(connection))]
    newest = sorted(edits, key=lambda entry: entry.start, reverse=True)
    entries = [
        *edits,
        *_creations(connection),
        *_alerts(connection),
        *_warnings(connection),
        # New kinds of errors say more than old ones.
        *problem_entries(connection, newest=True),
        *health_entries(connection),
    ]
    sections = {
        "WHAT WAS EDITED OR DELETED, newest first": [
            *map(line, newest[:MOST_EDITS]),
            *([f"... and {len(newest) - MOST_EDITS} older edits"] * (len(newest) > MOST_EDITS)),
        ],
        "WHAT DOESN'T WORK NOW, OR RUNS SHORT": _troubles(connection, troubles),
        "A CLOSER LOOK AT WHAT DOESN'T WORK OR WAS JUST EDITED": [
            Reader(connection, graph).describe(entity)
            for entity in _interesting(connection, troubles, problem)
        ],
        "EVERYTHING THAT HAPPENED, oldest first": [
            *map(line, sorted(entries, key=lambda entry: entry.start))
        ],
        "WHAT EACH TABLE COVERS (times are UTC)": [
            f"{name}: {span(start, end)}, {rows} rows"
            for name, start, end, rows in connection.execute(ALL_COVERAGE).fetchall()
        ],
    }
    return "\n\n".join(
        "\n".join([title, *(lines or ["nothing recorded"])]) for title, lines in sections.items()
    )


def _interesting(
    connection: duckdb.DuckDBPyConnection, troubles: Sequence[Trouble], problem: str
) -> list[str]:
    """Begin with the namespaces in question. Broken and edited objects take turns."""
    edited = [
        f"{namespace or 'cluster'}/{kind}/{name}"
        for namespace, kind, name in connection.execute(LAST_EDITED).fetchall()
    ]
    broken = [trouble.owner or trouble.entity for trouble in troubles]
    both = chain.from_iterable(zip_longest(dict.fromkeys(edited), dict.fromkeys(broken)))
    named = {*re.findall(r"[a-z0-9-]+", problem)}
    found = dict.fromkeys(entity for entity in both if entity)
    return sorted(found, key=lambda entity: entity.split("/")[0] not in named)[:CLOSER_LOOKS]


def _troubles(connection: duckdb.DuckDBPyConnection, troubles: Sequence[Trouble]) -> list[str]:
    """Show pods below the workload that they belong to, and similar ones only once."""
    own = {trouble.entity: trouble for trouble in troubles if not trouble.owner}
    pods = [trouble for trouble in troubles if trouble.owner]
    broken = dict.fromkeys(trouble.owner or trouble.entity for trouble in troubles)
    lines = []
    for entity in broken:
        itself = own.get(entity)
        lines.append(f"[{itself.ref}] {entity} {itself.text}" if itself else entity)
        lines += _alike([pod for pod in pods if pod.owner == entity])
    [(workloads,)] = connection.execute(COUNT_WORKLOADS, [[*WORKLOADS]]).fetchall()
    healthy = workloads - sum(entity.split("/")[1] in WORKLOADS for entity in broken)
    others = f"the other {healthy}" if broken else f"all {healthy}"
    return [*lines, f"All pods of {others} workloads are ready."]


def _alike(pods: Sequence[Trouble]) -> Iterator[str]:
    """Pods of one workload usually fail in the same way, apart from names and numbers."""
    groups: dict[str, list[Trouble]] = {}
    for pod in pods:
        groups.setdefault(_plain(pod.text), []).append(pod)
    for first, *others in groups.values():
        name = first.entity.rsplit("/", 1)[1]
        more = f" (and {len(others)} more pods like it)" if others else ""
        yield f"  - [{first.ref}] {name}{more}: {first.text}"


def _plain(text: str) -> str:
    return " ".join(word for word in text.split() if not any(sign.isdigit() for sign in word))


def _creations(connection: duckdb.DuckDBPyConnection) -> Iterator[Entry]:
    """An application comes with dozens of objects. One that is created alone stands out."""
    rows = connection.execute(CREATED).fetchall()
    for namespace, own in groupby(rows, key=lambda row: row[2]):
        for burst in _bursts([*own]):
            place = namespace or "cluster"
            if len(burst) < FEW:
                for time, row_id, _, name, content in burst:
                    text = f"{place}/{name} was created: {shorten(content)}"
                    yield Entry(start=time, source="change", ref=f"changes:{row_id}", text=text)
                continue
            names = ", ".join(name for *_, name, _ in burst)
            yield Entry(
                start=burst[0][0],
                end=burst[-1][0],
                source="change",
                ref=f"changes:{burst[0][1]}",
                text=f"{len(burst)} objects were created together in {place}: {shorten(names)}",
            )


def _bursts(rows: Iterable[tuple[Any, ...]]) -> list[list[tuple[Any, ...]]]:
    bursts: list[list[tuple[Any, ...]]] = []
    last: datetime | None = None
    for row in rows:
        if last is None or row[0] - last > PAUSE:
            bursts.append([])
        bursts[-1].append(row)
        last = row[0]
    return bursts


def _alerts(connection: duckdb.DuckDBPyConnection) -> Iterator[Entry]:
    for start, end, row_id, name, namespace, description, subjects in connection.execute(
        ALERTS
    ).fetchall():
        if start:
            text = f"{name} in {namespace or 'the cluster'} on {_names(subjects)}: "
            yield Entry(
                start=start,
                end=end,
                source="alert",
                ref=f"alerts:{row_id}",
                text=text + shorten(description),
            )


def _warnings(connection: duckdb.DuckDBPyConnection) -> Iterator[Entry]:
    for start, end, count, row_id, namespace, kind, reason, message, names in connection.execute(
        WARNINGS
    ).fetchall():
        yield Entry(
            start=start,
            end=end,
            source="event",
            ref=f"events:{row_id}",
            text=f"{namespace or 'cluster'}/{kind}/{_names(names)} {reason} ({count} times): "
            f"{shorten(message)}",
        )


def _names(names: Sequence[str]) -> str:
    known = [name for name in names if name]
    more = f" and {len(known) - MOST_ALIKE} more" if len(known) > MOST_ALIKE else ""
    return f"{', '.join(known[:MOST_ALIKE])}{more}"
