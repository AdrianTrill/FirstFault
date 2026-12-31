"""Shows all that is recorded about some entities at once, like kubectl describe and more."""

import json
import re
from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Annotated, Any

import duckdb
import yaml
from pydantic import BaseModel, BeforeValidator, Field
from stirrup.core.models import Tool, ToolResult

from firstfault.agent.answers import unwrap
from firstfault.agent.condition import LATEST, find_troubles
from firstfault.agent.evidence import cited_in
from firstfault.agent.graph import Graph, owner_of
from firstfault.agent.timeline import clock, edit_text
from firstfault.agent.toolbox import find_node, neighbours
from firstfault.agent.usage import read_use

MOST_ENTITIES = 6
LONGEST_BODY = 5000
LONGEST_LINE = 400
MOST_PODS, MOST_EVENTS, MOST_PATTERNS, LAST_LINES, MOST_CHANGES = 8, 15, 12, 6, 20
MOST_MENTIONS = 10
# These only repeat what another object says.
DERIVED = ("Pod", "ReplicaSet", "EndpointSlice", "ControllerRevision", "Job")
UNSAID = ("metadata", "status")
# Kubernetes' own bookkeeping, which takes up most of an object.
NOISE = {"managedFields", "uid", "resourceVersion", "generation", "selfLink", "ownerReferences"}
# What Kubernetes fills in if nobody asks for anything else.
DEFAULTS: dict[str, Any] = {
    "creationTimestamp": None,
    "dnsPolicy": "ClusterFirst",
    "failureThreshold": 3,
    "progressDeadlineSeconds": 600,
    "protocol": "TCP",
    "restartPolicy": "Always",
    "revisionHistoryLimit": 10,
    "schedulerName": "default-scheduler",
    "securityContext": {},
    "successThreshold": 1,
    "terminationGracePeriodSeconds": 30,
    "terminationMessagePath": "/dev/termination-log",
    "terminationMessagePolicy": "File",
}

CHANGES = """
    SELECT row_id, time, action, field, old_value, new_value FROM changes
    WHERE kind = $kind AND namespace = $namespace AND name = $name ORDER BY time DESC LIMIT $most
"""
EVENTS = """
    SELECT max_by(row_id, time), min(time), max(time), kind, max_by(name, time), type, reason,
        sum(count), max_by(message, time)
    FROM events WHERE namespace = $namespace AND list_contains($names, name)
    GROUP BY kind, type, reason, regexp_replace(message, '\\w*\\d\\w*', '#', 'g')
    ORDER BY type = 'Normal', max(time) DESC LIMIT $most
"""
PATTERNS = """
    SELECT example, first, last, lines, body
    FROM log_patterns JOIN logs ON logs.row_id = example
    WHERE log_patterns.namespace = $namespace AND log_patterns.service = $name
    ORDER BY coalesce(status, 0) >= 500 OR upper(log_patterns.severity) IN ('ERROR', 'FATAL',
        'PANIC', 'WARN', 'WARNING') DESC, first DESC LIMIT $most
"""
NEWEST_LINES = """
    SELECT row_id, time, pod, body FROM (
        SELECT * FROM logs WHERE namespace = $namespace AND service = $name
        ORDER BY time DESC, row_id DESC LIMIT $most) ORDER BY time, row_id
"""
DELETED = """
    SELECT kind, namespace, name, row_id, old_value FROM changes WHERE action = 'deleted'
"""


class DescribeInput(BaseModel):
    """The entities to describe."""

    entities: Annotated[
        list[str],
        Field(
            min_length=1,
            max_length=MOST_ENTITIES,
            description="As namespace/Kind/name, such as shop/Deployment/web or cluster/Node/n1.",
        ),
        BeforeValidator(unwrap),
    ]


def describe_tool(
    connection: duckdb.DuckDBPyConnection, graph: Graph, shown: set[str]
) -> Tool[DescribeInput, None]:
    reader = Reader(connection, graph)

    def describe(params: DescribeInput) -> ToolResult[None]:
        text = "\n\n".join(reader.describe(entity) for entity in params.entities)
        shown.update(cited_in(text))
        return ToolResult(content=text)

    return Tool[DescribeInput, None](
        name="describe",
        description="Show all that is recorded about some entities: the whole object, its changes, "
        "pods, events, kinds of log lines, and what it depends on or is needed by.",
        parameters=DescribeInput,
        executor=describe,
    )


class Reader:
    def __init__(self, connection: duckdb.DuckDBPyConnection, graph: Graph) -> None:
        self.connection = connection
        self.graph = graph
        rows = connection.execute(LATEST).fetchall()
        self.bodies = {(kind, scope, name): json.loads(body) for kind, scope, name, _, body in rows}
        self.refs = {(kind, scope, name): f"objects:{row}" for kind, scope, name, row, _ in rows}
        self.troubles = {trouble.entity: trouble.text for trouble in find_troubles(connection)}
        self.uses = read_use(connection)
        deleted = connection.execute(DELETED).fetchall()
        self.gone = {
            f"{namespace or 'cluster'}/{kind}/{name}": f"was deleted, {last_seen} [changes:{row}]."
            for kind, namespace, name, row, last_seen in deleted
        }
        [(self.now,)] = connection.execute("SELECT max(seen_at) FROM objects").fetchall()

    def describe(self, entity: str) -> str:
        key = self._find(entity)
        if key is None:
            gone = self.gone.get(entity, "no object of this name is recorded.")
            return f"{entity}: {gone}"
        kind, namespace, name = key
        full = f"{namespace or 'cluster'}/{kind}/{name}"
        pods = [
            pod
            for pod in self.bodies
            if pod[0] == "Pod" and (pod == key or full in self._owners(pod))
        ]
        # Logs are kept under the name of the workload, or of the pod if there is none.
        owner = owner_of(namespace, self.bodies[key], self.bodies) if kind == "Pod" else None
        above = self._owners(key) if kind != "Pod" else []
        service = (owner or [full, *above][-1]).rpartition("/")[2]
        names = [name, *(pod for _, _, pod in pods), *self._between(key)]
        node = find_node(self.graph, full)
        parts = {
            "": [_show(self.bodies[key])],
            "Changes, newest first": self._changes(key),
            "Pods, and what they used in the last minutes": [
                self._pod(pod) for pod in pods[:MOST_PODS]
            ]
            + [f"and {len(pods) - MOST_PODS} more"] * (len(pods) > MOST_PODS),
            "Events": self._events(namespace, names),
            "Kinds of log lines, errors and new ones first": self._patterns(namespace, service),
            "Newest log lines": self._newest(namespace, service),
            "Dependencies": [neighbours(self.graph, node).render()] if node else [],
            "Also mentioned by": self._mentions(key, names),
        }
        texts = [
            f"{title}:\n{_indent(lines)}" if title else lines[0]
            for title, lines in parts.items()
            if lines
        ]
        return "\n".join([f"=== {full} [{self.refs[key]}]", *texts])

    def _find(self, entity: str) -> tuple[str, str, str] | None:
        """Accept a full name, or a bare one if it is the only one."""
        *before, name = entity.split("/")
        same = [key for key in self.bodies if key[2] == name]
        for kind, namespace, _ in same:
            if before == [namespace or "cluster", kind]:
                return kind, namespace, name
        return same[0] if len(same) == 1 else None

    def _owners(self, key: tuple[str, str, str]) -> list[str]:
        """List the job or replica set of a pod, and the workload that it belongs to."""
        kind, namespace, _ = key
        body = self.bodies[key]
        direct = [
            f"{namespace}/{owner['kind']}/{owner['name']}"
            for owner in body["metadata"].get("ownerReferences") or []
            if kind in ("Pod", "Job", "ReplicaSet")
        ]
        top = owner_of(namespace, body, self.bodies) if kind == "Pod" else None
        return [*direct, *([top] if top and top not in direct else [])]

    def _between(self, key: tuple[str, str, str]) -> list[str]:
        """List the replica sets of a deployment, or the jobs of a schedule."""
        kind, namespace, name = key
        return [
            other
            for (found, scope, other), body in self.bodies.items()
            if found in ("ReplicaSet", "Job") and scope == namespace
            for owner in body["metadata"].get("ownerReferences") or []
            if (owner["kind"], owner["name"]) == (kind, name)
        ]

    def _mentions(self, key: tuple[str, str, str], own: Sequence[str]) -> list[str]:
        """Find what acts on it without depending on it, such as a job, a policy or a webhook."""
        kind, namespace, name = key
        word = re.compile(rf"(?<![\w.-]){re.escape(name)}(?![\w-])")
        node = f"{namespace or 'cluster'}/{kind}/{name}"
        known = {*self.graph.predecessors(node)} if node in self.graph else set()
        found = [
            f"[{self.refs[other]}] {entity}"
            for other, body in self.bodies.items()
            if (entity := f"{other[1] or 'cluster'}/{other[0]}/{other[2]}") not in known
            and other[2] not in own
            and other[0] not in DERIVED
            and word.search(json.dumps({k: v for k, v in body.items() if k not in UNSAID}))
        ]
        more = [f"and {len(found) - MOST_MENTIONS} more"] * (len(found) > MOST_MENTIONS)
        return [*found[:MOST_MENTIONS], *more]

    def _pod(self, key: tuple[str, str, str]) -> str:
        _, namespace, name = key
        body = self.bodies[key]
        restarts = sum(
            each.get("restartCount", 0)
            for each in (body.get("status") or {}).get("containerStatuses") or []
        )
        state = self.troubles.get(f"{namespace}/Pod/{name}", "ready")
        host = (body.get("spec") or {}).get("nodeName", "no node")
        uses = [f"\n  {use}" for use in self.uses if (use.namespace, use.pod) == (namespace, name)]
        return f"[{self.refs[key]}] {name} on {host}, {restarts} restarts: {state}{''.join(uses)}"

    def _changes(self, key: tuple[str, str, str]) -> list[str]:
        kind, namespace, name = key
        values = {"kind": kind, "namespace": namespace, "name": name, "most": MOST_CHANGES}
        return [
            f"[changes:{row}] {self._at(time)} "
            + (edit_text(field, _cut(old), _cut(new)) if action == "updated" else action)
            for row, time, action, field, old, new in self._rows(CHANGES, values)
        ]

    def _events(self, namespace: str, names: Sequence[str]) -> list[str]:
        values = {"namespace": namespace, "names": [*names], "most": MOST_EVENTS}
        return [
            f"[events:{row}] {self._at(first)}-{last:%H:%M:%S} {kind}/{name} {type_} {reason} "
            f"({count} times): "
            f"{_cut(message)}"
            for row, first, last, kind, name, type_, reason, count, message in self._rows(
                EVENTS, values
            )
        ]

    def _patterns(self, namespace: str, service: str) -> list[str]:
        values = {"namespace": namespace, "name": service, "most": MOST_PATTERNS}
        return [
            f"[logs:{row}] {self._at(first)}-{last:%H:%M:%S}, {count} lines like: {_cut(body)}"
            for row, first, last, count, body in self._rows(PATTERNS, values)
        ]

    def _newest(self, namespace: str, service: str) -> list[str]:
        values = {"namespace": namespace, "name": service, "most": LAST_LINES}
        return [
            f"[logs:{row}] {self._at(time)} {pod}: {_cut(body)}"
            for row, time, pod, body in self._rows(NEWEST_LINES, values)
        ]

    def _at(self, time: datetime) -> str:
        return clock(time, self.now)

    def _rows(self, query: str, values: dict[str, Any]) -> Iterator[tuple[Any, ...]]:
        yield from self.connection.execute(query, values).fetchall()


def _show(body: dict[str, Any]) -> str:
    metadata = {key: value for key, value in body["metadata"].items() if key not in NOISE}
    rest = {key: value for key, value in body.items() if key not in ("apiVersion", "metadata")}
    text = yaml.safe_dump(
        _without_defaults({"metadata": metadata, **rest}), sort_keys=False, allow_unicode=True
    )
    if len(text) <= LONGEST_BODY:
        return text.rstrip()
    return f"{text[:LONGEST_BODY]}\n... ({len(text)} characters. Read the rest with run_sql.)"


def _without_defaults(value: Any) -> Any:
    if isinstance(value, list):
        return [_without_defaults(item) for item in value]
    if isinstance(value, dict):
        return {
            key: _without_defaults(item)
            for key, item in value.items()
            if key not in DEFAULTS or item != DEFAULTS[key]
        }
    return value


def _indent(lines: Sequence[str]) -> str:
    return "\n".join(f"  {line}" for part in lines for line in part.splitlines())


def _cut(text: str) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= LONGEST_LINE else f"{text[:LONGEST_LINE]}..."
