"""Writes a running cluster down as an incident, in the files that the benchmark uses.

So the loader, the graph and the agent work on a live cluster exactly as on the benchmark.
"""

import csv
import json
import re
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from firstfault.live.history import (
    Version,
    earlier_versions,
    event_time,
    hide_confidential,
    plain_time,
)
from firstfault.live.kubectl import ClusterError, Json, Kubectl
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
LINES_PER_POD = 3000
# How many logs to read at once.
READERS = 8
SEVERITY = re.compile(r"\b(fatal|panic|error|warn|info|debug)", re.IGNORECASE)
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
            folder / "otel_logs_raw.tsv", LOG_COLUMNS, _logs(kubectl, scope, objects)
        ),
        "spans": write_rows(
            folder / "otel_traces_raw.tsv",
            SPAN_COLUMNS,
            read_spans(scope.jaeger, start, end) if scope.jaeger else (),
        ),
    }
    (folder / "metrics").mkdir()
    counts["metric values"] = write_rows(
        folder / "metrics" / "prometheus.tsv",
        METRIC_COLUMNS,
        read_metrics(scope.prometheus, start, end) if scope.prometheus else (),
    )
    if scope.prometheus:
        (folder / "alerts").mkdir()
        name = f"alerts_at_{end:%Y-%m-%dT%H-%M-%S}.json"
        (folder / "alerts" / name).write_text(json.dumps(read_alerts(scope.prometheus)), "utf-8")
    return counts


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


def _logs(kubectl: Kubectl, scope: Scope, objects: Iterable[Json]) -> Iterator[Row]:
    bodies = [*objects]
    owners = {body["metadata"].get("uid"): body for body in bodies}
    pods = [
        body
        for body in bodies
        if body["kind"] == "Pod" and scope.covers(body["metadata"].get("namespace", ""))
    ]
    with ThreadPoolExecutor(READERS) as readers:
        for pod, lines in zip(
            pods, readers.map(partial(_log_lines, kubectl, scope), pods), strict=True
        ):
            for line in lines:
                time, _, message = line.partition(" ")
                severity = SEVERITY.search(message[:200])
                yield {
                    "Timestamp": plain_time(time),
                    "ServiceName": _workload(pod, owners),
                    "k8s_namespace": pod["metadata"].get("namespace", ""),
                    "k8s_pod_name": pod["metadata"]["name"],
                    "SeverityText": severity.group().upper() if severity else "",
                    "Body": message,
                    "TraceId": "",
                }


def _log_lines(kubectl: Kubectl, scope: Scope, pod: Json) -> list[str]:
    metadata = pod["metadata"]
    statuses = pod.get("status", {}).get("containerStatuses") or []
    restarted = any(status.get("restartCount") for status in statuses)
    lines = []
    for previous in (True, False) if restarted else (False,):
        # A container that never started has no log. Its events say why.
        with suppress(ClusterError):
            lines += kubectl.logs(
                metadata.get("namespace", ""),
                metadata["name"],
                minutes=scope.minutes,
                lines=LINES_PER_POD,
                previous=previous,
            ).splitlines()
    return lines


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
