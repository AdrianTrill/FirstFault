"""Reads metrics and alerts from Prometheus and traces from Jaeger, if the cluster has them."""

import json
import time
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from firstfault.live.kubectl import ClusterError, Json

# What FirstFault can use: calls and latency per service, and what containers consume.
METRICS = (
    "traces_span_metrics_calls_total|traces_span_metrics_duration_milliseconds_bucket|"
    "container_cpu_usage_seconds_total|container_cpu_cfs_throttled_periods_total|"
    "container_cpu_cfs_periods_total|container_memory_working_set_bytes|"
    "kube_pod_container_status_restarts_total|kube_resourcequota"
)
STEP_SECONDS = 30
MOST_TRACES = 400
SECONDS = 60
# How long to wait before asking a server again that didn't answer.
PAUSES = (2, 6)
COLUMNS = {
    "pod_name": ("pod", "k8s_pod_name"),
    "service_name": ("service_name",),
    "namespace": ("namespace", "k8s_namespace_name"),
    "status_code": ("status_code",),
    "bucket_le": ("le",),
}

type Row = dict[str, Any]


def read_metrics(prometheus: str, start: datetime, end: datetime) -> Iterator[Row]:
    query = {
        "query": f'{{__name__=~"{METRICS}"}}',
        "start": start.timestamp(),
        "end": end.timestamp(),
        "step": STEP_SECONDS,
    }
    reply = _get(f"{prometheus.rstrip('/')}/api/v1/query_range?{urlencode(query)}")
    for series in reply["data"]["result"]:
        labels = series["metric"]
        name = labels.pop("__name__")
        known = {
            column: next((labels[label] for label in names if label in labels), "")
            for column, names in COLUMNS.items()
        }
        for moment, value in series["values"]:
            at = _time(float(moment))
            yield {"timestamp": at, "metric_name": name, "value": value, **known, "tags": labels}


def read_alerts(prometheus: str) -> Iterator[Json]:
    yield from _get(f"{prometheus.rstrip('/')}/api/v1/alerts")["data"]["alerts"]


def read_spans(jaeger: str, start: datetime, end: datetime) -> Iterator[Row]:
    base = jaeger.rstrip("/")
    seen = set()
    for service in _get(f"{base}/api/services")["data"] or []:
        query = {
            "service": service,
            "start": int(start.timestamp() * 1e6),
            "end": int(end.timestamp() * 1e6),
            "limit": MOST_TRACES,
        }
        for trace in _get(f"{base}/api/traces?{urlencode(query)}")["data"] or []:
            if trace["traceID"] not in seen:
                seen.add(trace["traceID"])
                yield from _spans(trace)


def _spans(trace: Json) -> Iterator[Row]:
    for span in trace["spans"]:
        tags = {tag["key"]: str(tag["value"]) for tag in span.get("tags") or []}
        parents = [
            link["spanID"] for link in span.get("references") or [] if link["refType"] == "CHILD_OF"
        ]
        failed = tags.get("error") == "True" or tags.get("otel.status_code") == "ERROR"
        yield {
            "Timestamp": _time(span["startTime"] / 1e6),
            "TraceId": span["traceID"],
            "SpanId": span["spanID"],
            "ParentSpanId": parents[0] if parents else "",
            "ServiceName": trace["processes"][span["processID"]]["serviceName"],
            "SpanName": span["operationName"],
            "SpanKind": tags.pop("span.kind", ""),
            "Duration": span["duration"] * 1000,
            "StatusCode": "Error" if failed else "Unset",
            "StatusMessage": tags.pop("otel.status_description", ""),
            "SpanAttributes": tags,
        }


def _time(seconds: float) -> str:
    moment = datetime(1970, 1, 1) + timedelta(seconds=seconds)
    return moment.isoformat(sep=" ", timespec="microseconds")


def _get(url: str, pauses: Sequence[float] = PAUSES) -> Json:
    """A busy server may turn a request away, so ask again before giving up."""
    try:
        with urlopen(url, timeout=SECONDS) as reply:
            return dict(json.load(reply))
    except (URLError, TimeoutError, ValueError) as error:
        if pauses:
            time.sleep(pauses[0])
            return _get(url, pauses[1:])
        address = url.split("/api/")[0]
        raise ClusterError(f"{address} did not answer: {error}") from error
