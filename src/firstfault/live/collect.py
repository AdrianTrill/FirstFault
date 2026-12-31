"""Writes a running cluster down as an incident, in the files that the benchmark uses.

So the loader, the graph and the agent work on a live cluster exactly as on the benchmark.
"""

import csv
import json
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from firstfault.agent.graph import owner_of
from firstfault.data.changes import LAST_SEEN
from firstfault.live.history import Version, earlier_versions, event_time
from firstfault.live.kubectl import (
    GROUPS,
    MOST_OF_A_KIND,
    ClusterError,
    Json,
    Kubectl,
    group_of,
)
from firstfault.live.logs import read_logs
from firstfault.live.privacy import hide_confidential
from firstfault.live.telemetry import Row, read_alerts, read_metrics, read_spans

OBJECT_COLUMNS = ("Timestamp", "Body")
LOG_COLUMNS = (
    "Timestamp",
    "ServiceName",
    "k8s_namespace",
    "k8s_pod_name",
    "SeverityText",
    "Body",
    "TraceId",
)
SPAN_COLUMNS = (
    "Timestamp",
    "TraceId",
    "SpanId",
    "ParentSpanId",
    "ServiceName",
    "SpanName",
    "SpanKind",
    "Duration",
    "StatusCode",
    "StatusMessage",
    "SpanAttributes",
)
METRIC_COLUMNS = (
    "timestamp",
    "metric_name",
    "value",
    "pod_name",
    "service_name",
    "namespace",
    "status_code",
    "bucket_le",
    "tags",
)
GAPS = "gaps.json"
# What is kept of an object that is gone.
IDENTITY = ("name", "namespace", "uid", "ownerReferences", "creationTimestamp")
SYSTEM_NAMESPACES = ("kube-system", "kube-public", "kube-node-lease", "local-path-storage")


@dataclass(frozen=True)
class Scope:
    """Which part of the cluster to read, and how far back."""

    minutes: int
    namespaces: tuple[str, ...] = ()
    prometheus: str = ""
    jaeger: str = ""

    def covers(self, namespace: str) -> bool:
        if self.namespaces:
            return namespace in self.namespaces
        return namespace not in SYSTEM_NAMESPACES


class Gaps(BaseModel):
    """What could not be read, so that nobody takes it for absent."""

    # Pods whose log is missing its beginning, and from when on it was read.
    logs: dict[str, str] = {}
    # Why logs could not be read, and of which running pods.
    unread: dict[str, list[str]] = {}
    # Kinds of objects that the user may not list, or that took too long.
    kinds: list[str] = []
    # Why other objects could not be listed.
    failed: list[str] = []
    # Metrics, alerts or traces that could not be read, and why. They often fail with the rest.
    telemetry: dict[str, str] = {}


def read_gaps(folder: Path) -> Gaps:
    path = folder / GAPS
    return Gaps.model_validate_json(path.read_text("utf-8")) if path.exists() else Gaps()


def record_objects(kubectl: Kubectl, objects: Sequence[Json], recording: Path) -> int:
    """Add what changed or disappeared since the last look, and return how many objects that is."""
    versions = read_recording(recording)
    known = {_write_number(body) for _, body in versions}
    new = [hide_confidential(body) for body in objects if _write_number(body) not in known]
    if versions and kubectl.saw_everything():
        last_look = datetime.fromtimestamp(recording.stat().st_mtime, UTC)
        new.extend(_gone(versions, objects, last_look))
    recording.parent.mkdir(parents=True, exist_ok=True)
    now = _format(datetime.now(UTC))
    with recording.open("a", encoding="utf-8") as file:
        file.writelines(f"{json.dumps([now, body])}\n" for body in new)
    # Its own time tells when somebody last looked, even if nothing had changed.
    recording.touch()
    return len(new)


def _gone(
    versions: Iterable[Version], objects: Sequence[Json], last_look: datetime
) -> Iterator[Json]:
    """Give everything that isn't there any more a last version that says so."""
    counts = Counter(body["kind"] for body in objects)
    present = {_identity(body) for body in objects}
    # A kind is called differently as soon as another extension uses the same name.
    ids = {body["metadata"]["uid"] for body in objects}
    for identity, body in {_identity(body): body for _, body in versions}.items():
        metadata = body["metadata"]
        # Extensions can have very many objects, and then only some are read.
        cut = group_of(body) not in GROUPS and counts[body["kind"]] >= MOST_OF_A_KIND
        if LAST_SEEN in body or identity in present or metadata["uid"] in ids or cut:
            continue
        kept = {key: metadata[key] for key in IDENTITY if key in metadata}
        yield {
            "kind": body["kind"],
            "metadata": kept | {"resourceVersion": "gone"},
            LAST_SEEN: _format(last_look)[:19],
        }


def _write_number(body: Json) -> tuple[str, str]:
    """Kubernetes gives an object a new number with every write."""
    metadata = body["metadata"]
    return metadata["uid"], metadata["resourceVersion"]


def read_recording(recording: Path) -> list[Version]:
    if not recording.exists():
        return []
    return [
        (time, body) for time, body in map(json.loads, recording.read_text("utf-8").splitlines())
    ]


def collect(kubectl: Kubectl, scope: Scope, folder: Path, recording: Path) -> dict[str, int]:
    """Write one incident folder, and return how much of everything it holds."""
    gaps = Gaps()
    end = datetime.now(UTC)
    start = end - timedelta(minutes=scope.minutes)
    objects = kubectl.objects()
    record_objects(kubectl, objects, recording)
    recorded = _relevant(read_recording(recording), objects, start)
    first: dict[str, Version] = {}
    for time, body in recorded:
        first.setdefault(body["metadata"]["uid"], (time, body))
    events = kubectl.events()
    earlier = earlier_versions(first.values(), map(hide_confidential, objects), events)
    folder.mkdir(parents=True)
    counts = {
        "objects": write_rows(
            folder / "k8s_objects_raw.tsv",
            OBJECT_COLUMNS,
            _objects([*earlier, *recorded], start),
        ),
        "events": write_rows(
            folder / "k8s_events_raw.tsv",
            OBJECT_COLUMNS,
            (
                {"Timestamp": _format(end), "Body": event}
                for event in events
                if event_time(event) >= _format(start)
            ),
        ),
        "log lines": write_rows(
            folder / "otel_logs_raw.tsv", LOG_COLUMNS, _log_rows(kubectl, scope, objects, gaps)
        ),
        **_telemetry(scope, folder, start, end, gaps.telemetry),
    }
    gaps.kinds.extend(sorted(kubectl.refused | kubectl.too_slow))
    gaps.failed.extend(sorted(kubectl.failed))
    (folder / GAPS).write_text(gaps.model_dump_json(), "utf-8")
    return counts


def _telemetry(
    scope: Scope, folder: Path, start: datetime, end: datetime, missing: dict[str, str]
) -> dict[str, int]:
    """Write what Jaeger and Prometheus know. If one doesn't answer, the rest still counts."""

    def available(what: str, rows: Iterable[Row]) -> Iterator[Row]:
        try:
            yield from rows
        except ClusterError as error:
            missing[what] = str(error)

    spans = read_spans(scope.jaeger, start, end) if scope.jaeger else ()
    metrics = (
        read_metrics(scope.prometheus, start, end, scope.namespaces) if scope.prometheus else ()
    )
    alerts = [*available("alerts", read_alerts(scope.prometheus))] if scope.prometheus else []
    for name in ("alerts", "metrics"):
        (folder / name).mkdir()
    name = f"alerts_at_{end:%Y-%m-%dT%H-%M-%S}.json"
    (folder / "alerts" / name).write_text(json.dumps(alerts), "utf-8")
    return {
        "spans": write_rows(
            folder / "otel_traces_raw.tsv", SPAN_COLUMNS, available("traces", spans)
        ),
        "metric values": write_rows(
            folder / "metrics" / "prometheus.tsv", METRIC_COLUMNS, available("metrics", metrics)
        ),
    }


def _relevant(
    recorded: Iterable[Version], objects: Iterable[Json], start: datetime
) -> list[Version]:
    """Forget what was gone before the period began, such as the pods of an earlier rollout.

    An older recording may show confidential values that are hidden by now.
    """
    versions = [(time, hide_confidential(body)) for time, body in recorded]
    wanted = {_identity(body) for body in objects} | {
        _identity(body) for _, body in versions if body.get(LAST_SEEN, "") >= _format(start)
    }
    return [(time, body) for time, body in versions if _identity(body) in wanted]


def _identity(body: Json) -> tuple[str, str, str]:
    metadata = body["metadata"]
    return body["kind"], metadata.get("namespace", ""), metadata["name"]


def _objects(versions: Iterable[Version], start: datetime) -> Iterator[Row]:
    """Keep each object's versions since the start, and the last one before it for comparison."""
    newest_old: dict[tuple[str, str, str], Row] = {}
    for time, body in sorted(versions, key=lambda version: version[0]):
        key = _identity(body)
        row = {"Timestamp": time, "Body": body}
        if time < _format(start):
            newest_old[key] = row
        else:
            if key in newest_old:
                yield newest_old.pop(key)
            yield row
    yield from newest_old.values()


def _log_rows(kubectl: Kubectl, scope: Scope, objects: Iterable[Json], gaps: Gaps) -> Iterator[Row]:
    """Return every line, and note which logs are incomplete."""
    bodies = {_identity(body): body for body in objects}
    pods = [
        body
        for (kind, namespace, _), body in bodies.items()
        if kind == "Pod" and scope.covers(namespace)
    ]
    for log in read_logs(kubectl, pods, scope.minutes):
        if log.cut:
            gaps.logs[log.name] = log.start
        if log.problem:
            gaps.unread.setdefault(log.problem, []).append(log.name)
        _, namespace, name = _identity(log.pod)
        owner = owner_of(namespace, log.pod, bodies)
        yield from log.rows(owner.rpartition("/")[2] if owner else name)


def write_rows(path: Path, columns: tuple[str, ...], rows: Iterable[Row]) -> int:
    """Write a table in the benchmark's format, and return how many rows it has."""
    count = 0
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_cell(row[column]) for column in columns])
            count += 1
    return count


def _cell(value: Any) -> Any:
    return json.dumps(value) if isinstance(value, dict) else value


def _format(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S.%f")
