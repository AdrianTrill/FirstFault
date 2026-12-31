"""Writes a running cluster down as an incident, in the files that the benchmark uses.

So the loader, the graph and the agent work on a live cluster exactly as on the benchmark.
"""

import csv
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from firstfault.live.history import (
    Version,
    earlier_versions,
    event_time,
    hide_confidential,
)
from firstfault.live.kubectl import ClusterError, Json, Kubectl
from firstfault.live.logs import read_logs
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
    # Kinds of objects that the user may not list.
    kinds: list[str] = []
    # Metrics, alerts or traces that could not be read, and why. They often fail with the rest.
    telemetry: dict[str, str] = {}


def read_gaps(folder: Path) -> Gaps:
    path = folder / GAPS
    return Gaps.model_validate_json(path.read_text("utf-8")) if path.exists() else Gaps()


def record_objects(objects: Iterable[Json], recording: Path) -> int:
    """Add the objects that changed since the last recording, and return how many there were."""
    known = {_write_number(body) for _, body in read_recording(recording)}
    now = _format(datetime.now(UTC))
    new = [body for body in objects if _write_number(body) not in known]
    recording.parent.mkdir(parents=True, exist_ok=True)
    with recording.open("a", encoding="utf-8") as file:
        for body in new:
            file.write(json.dumps([now, hide_confidential(body)]) + "\n")
    return len(new)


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
    record_objects(objects, recording)
    recorded = _relevant(read_recording(recording), objects, start)
    first: dict[str, Version] = {}
    for time, body in recorded:
        first.setdefault(body["metadata"]["uid"], (time, body))
    events = kubectl.events()
    earlier = earlier_versions(first.values(), map(hide_confidential, objects), events)
    folder.mkdir(parents=True)
    counts = {
        "objects": write_rows(
            folder / "k8s_objects_raw.tsv", OBJECT_COLUMNS, _objects([*earlier, *recorded], start)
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
    gaps.kinds.extend(sorted(kubectl.refused))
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
    metrics = read_metrics(scope.prometheus, start, end) if scope.prometheus else ()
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
    """Forget what was gone before the period began, such as the pods of an earlier rollout."""
    existing = {body["metadata"]["uid"] for body in objects}
    return [
        (time, body)
        for time, body in recorded
        if body["metadata"]["uid"] in existing or time >= _format(start)
    ]


def _objects(versions: Iterable[Version], start: datetime) -> Iterator[Row]:
    """Keep each object's versions since the start, and the last one before it for comparison."""
    newest_old: dict[tuple[str, str, str], Row] = {}
    for time, body in sorted(versions, key=lambda version: version[0]):
        metadata = body["metadata"]
        key = (body["kind"], metadata.get("namespace", ""), metadata["name"])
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
    bodies = [*objects]
    owners = {body["metadata"].get("uid"): body for body in bodies}
    pods = [
        body
        for body in bodies
        if body["kind"] == "Pod" and scope.covers(body["metadata"].get("namespace", ""))
    ]
    for log in read_logs(kubectl, pods, scope.minutes):
        if log.cut:
            gaps.logs[log.name] = log.start
        if log.problem:
            gaps.unread.setdefault(log.problem, []).append(log.name)
        yield from log.rows(_workload(log.pod, owners))


def _workload(body: Json, owners: dict[str, Json]) -> str:
    """Follow the owners up from a pod to its deployment."""
    for owner in body["metadata"].get("ownerReferences") or []:
        if owner["uid"] in owners:
            return _workload(owners[owner["uid"]], owners)
    return str(body["metadata"]["name"])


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
