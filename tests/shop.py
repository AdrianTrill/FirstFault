"""A made-up web shop outage: at 10:05 someone breaks the address that payment uses for the bank,
and restarts web at the same time.

It can be written in both of the benchmark's file layouts, which must load the same way.
"""

import csv
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Literal

type Layout = Literal["nested", "flat"]
type Json = dict[str, Any]

BEFORE, CHANGED, RESTARTED, AFTER = "10:00:00", "10:05:00", "10:05:02", "10:10:00"
POD = "payment-5d4f8c7b9f-x2x4z"


def write_shop(folder: Path, layout: Layout) -> Path:
    incident = folder / f"Shop-{layout}"
    (incident / "alerts").mkdir(parents=True)
    (incident / "metrics").mkdir()
    _write_objects(incident / "k8s_objects_raw.tsv", layout)
    _write_events(incident / "k8s_events_raw.tsv", layout)
    _write_logs(incident / "otel_logs_raw.tsv", layout)
    _write_spans(incident / "otel_traces_raw.tsv", layout)
    _write_metrics(incident / "metrics" / "service_payment_raw.tsv", layout)
    _write_alerts(incident / "alerts")
    return incident


def deployment(
    name: str, env: dict[str, str], edited: str = "", restarted: bool = False, **pod: Any
) -> Json:
    variables = [{"name": key, "value": value} for key, value in env.items()]
    template: Json = {"labels": {"app": name}}
    if restarted:
        template["annotations"] = {"kubectl.kubernetes.io/restartedAt": edited}
    return {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {
            "name": name,
            "namespace": "shop",
            "creationTimestamp": "2025-01-01T00:00:00Z",
            "managedFields": [{"time": f"2025-01-01T{edited}Z"}] if edited else [],
        },
        "spec": {
            "template": {
                "metadata": template,
                "spec": {"containers": [{"name": name, "env": variables}], **pod},
            }
        },
    }


def _simple(kind: str, name: str, namespace: str = "shop", **body: Any) -> Json:
    metadata = {"name": name, "namespace": namespace, **body.pop("metadata", {})}
    return {"kind": kind, "metadata": metadata, **body}


def _objects() -> list[tuple[str, Json]]:
    mount: Json = {"volumes": [{"name": "flags", "configMap": {"name": "flags"}}]}
    owner = {"kind": "Deployment", "name": "payment"}
    replica_set = {"kind": "ReplicaSet", "name": "payment-5d4f8c7b9f"}
    steady = [
        deployment("web", {"PAYMENT_ADDR": "payment:8080"}),
        deployment("bank", {}),
        _simple("ConfigMap", "flags", data={"flags.json": '{"slowCheckout": "off"}'}),
        _simple("ReplicaSet", replica_set["name"], metadata={"ownerReferences": [owner]}),
        _simple(
            "Pod", POD, metadata={"ownerReferences": [replica_set]}, spec={"nodeName": "node-1"}
        ),
        *(
            _simple("Service", name, spec={"selector": {"app": name}})
            for name in ("web", "payment", "bank")
        ),
    ]
    return [
        *((BEFORE, body) for body in steady),
        (BEFORE, deployment("payment", {"BANK_ADDR": "http://bank:8080"}, **mount)),
        (AFTER, deployment("payment", {"BANK_ADDR": "http://bank:1"}, edited=CHANGED, **mount)),
        (AFTER, deployment("web", {"PAYMENT_ADDR": "payment:8080"}, RESTARTED, restarted=True)),
    ]


def _write_objects(path: Path, layout: Layout) -> None:
    rows = [(f"2025-01-01 {time}.123456789", json.dumps(body)) for time, body in _objects()]
    columns = ["Timestamp", "Body"] if layout == "nested" else ["timestamp", "body"]
    _write(path, columns, rows)


EVENTS = [
    ("10:06:30", "Warning", "BackOff", "shop", "Pod", POD, "Back-off restarting container"),
    # Differs from the one above only in its message, so the numbering has to break the tie.
    ("10:06:30", "Warning", "BackOff", "shop", "Pod", POD, "Back-off pulling image"),
    (
        "10:01:00",
        "Normal",
        "Spawned",
        "chaos",
        "Schedule",
        "slow-web",
        "Create new object: slow-web-abc12",
    ),
    (
        "10:01:05",
        "Normal",
        "Applied",
        "chaos",
        "NetworkChaos",
        "slow-web-abc12",
        "Successfully apply chaos for shop/web-7c9d8e6f5a-q1w2e/web",
    ),
]


def _write_events(path: Path, layout: Layout) -> None:
    if layout == "flat":
        columns = "timestamp event_type event_kind reason object_namespace object_kind object_name"
        rows = [
            (f"2025-01-01 {time}", "ADDED", type_, reason, namespace, kind, name, message)
            for time, type_, reason, namespace, kind, name, message in EVENTS
        ]
        # This layout repeats every event as a row without its object.
        blanks = [(time, "ADDED", kind, reason, *[""] * 4) for time, _, kind, reason, *_ in rows]
        _write(path, [*columns.split(), "message"], [*rows, *blanks])
        return
    bodies = [
        {
            "type": "ADDED",
            "object": {
                "type": type_,
                "reason": reason,
                "note": message,
                "eventTime": f"2025-01-01T{time}Z",
                "regarding": {"namespace": namespace, "kind": kind, "name": name},
            },
        }
        for time, type_, reason, namespace, kind, name, message in EVENTS
    ]
    _write(path, ["Timestamp", "Body"], [("2025-01-01 10:11:00", json.dumps(b)) for b in bodies])


def _write_logs(path: Path, layout: Layout) -> None:
    message = "Could not reach http://bank:1:\tconnection refused"
    if layout == "nested":
        columns = ["Timestamp", "ServiceName", "SeverityText", "Body", "ResourceAttributes"]
        place = f"{{'k8s.namespace.name': 'shop', 'k8s.pod.name': '{POD}'}}"
        _write(path, columns, [("2025-01-01 10:06:00.5", "payment", "ERROR", message, place)])
    else:
        columns = ["timestamp", "service_name", "severity_text", "body", "k8s_namespace"]
        row = ("2025-01-01 10:06:00.5", "payment", "ERROR", message, "shop", POD)
        _write(path, [*columns, "k8s_pod_name"], [row])


def _write_spans(path: Path, layout: Layout) -> None:
    names = ["Timestamp", "TraceId", "SpanId", "ParentSpanId", "ServiceName", "SpanName"]
    columns = [*names, "Duration", "StatusCode"]
    if layout == "flat":
        flat = ["timestamp", "trace_id", "span_id", "parent_span_id", "service_name", "span_name"]
        columns = [*flat, "duration", "status_code"]
    start = "2025-01-01 10:06:01"
    _write(
        path,
        columns,
        [
            (start, "t1", "a", "", "web", "POST /checkout", "9000000", "Error"),
            (start, "t1", "b", "a", "payment", "charge", "5000000", "Error"),
            (start, "t2", "c", "", "payment", "charge", "5000000", "Unset"),
            (start, "t2", "d", "c", "bank", "transfer", "2000000", "Unset"),
        ],
    )


def _write_metrics(path: Path, layout: Layout) -> None:
    """Payment gets 60 calls a minute, and from 10:06 half of them fail."""
    columns = ["metric_name", "timestamp", "value", "service_name", "bucket_le", "status_code"]
    columns.append("pod_name")
    rows: list[tuple[str, ...]] = []
    for minute in range(12):
        time = f"2025-01-01 10:{minute:02}:30"
        for limit in ("100.0", "+Inf"):
            name = "traces_span_metrics_duration_milliseconds_bucket"
            rows.append((name, time, str(60 * minute), "payment", limit, "", ""))
        if minute >= 6:
            errors = str(30 * (minute - 5))
            name = "traces_span_metrics_calls_total"
            rows.append((name, time, errors, "payment", "", "STATUS_CODE_ERROR", ""))
        name = "container_memory_working_set_bytes"
        rows.append((name, time, str(50 * 1024**2), "", "", "", POD))
    if layout == "nested":
        columns.append("tags")
        rows = [(*row, "{'span_name': 'charge', 'container': 'main'}") for row in rows]
    # The exports repeat every row.
    _write(path, columns, [row for row in rows for _ in range(4)])


def _write_alerts(folder: Path) -> None:
    alerts = [
        _alert("Watchdog", "2025-01-01T09:00:00.5Z", severity="none"),
        _alert("CertificateExpiry", "2025-01-01T09:30:00Z"),
        _alert("ErrorRate", "2025-01-01T10:07:00Z", namespace="shop", service_name="payment"),
        _alert("Replicas", "2025-01-01T10:08:00Z", deployment="payment", pod="exporter-0"),
    ]
    for minute in ("08", "09"):
        path = folder / f"alerts_at_2025-01-01T10-{minute}-00.000000.json"
        path.write_text(json.dumps(alerts if minute == "08" else {"data": {"alerts": alerts}}))


def _alert(name: str, started: str, **labels: str) -> Json:
    return {
        "labels": {"alertname": name, "severity": "warning", **labels},
        "annotations": {"description": f"{name} is firing"},
        "activeAt": started,
        "state": "firing",
    }


def _write(path: Path, columns: Iterable[str], rows: Iterable[Iterable[str]]) -> None:
    with path.open("w", newline="") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(columns)
        writer.writerows(rows)
