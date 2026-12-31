"""Reads metrics and alerts from Prometheus and traces from Jaeger, if the cluster has them."""

import json
import time
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta
from http.client import HTTPException
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

from firstfault.live.kubectl import ClusterError, Json

# What FirstFault works with itself: calls and latency per service, and what containers consume.
METRICS = (
    "traces_span_metrics_calls_total|traces_span_metrics_duration_milliseconds_bucket|"
    "container_cpu_usage_seconds_total|container_cpu_cfs_throttled_periods_total|"
    "container_cpu_cfs_periods_total|container_memory_working_set_bytes|"
    "kube_pod_container_status_restarts_total|kube_resourcequota"
)
# Everything else is what applications count themselves, apart from what the machinery below them
# does. The buckets of a histogram are many, and only useful together.
MACHINERY = (
    "(ALERTS|aggregator|alertmanager|apiextensions|apiserver|authentication|authorization|cadvisor|"
    "calico|container|coredns|csi|etcd|felix|go|kube|kubelet|kubeproxy|kubernetes|loki|machine|"
    "net_conntrack|node|otelcol|process|prometheus|promhttp|rest_client|scheduler|scrape|storage|"
    "traces|workqueue)(_.*)?|.*_bucket|up"
)
MOST_SERIES = 2000
STEP_SECONDS, OWN_STEP_SECONDS = 30, 60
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


def read_metrics(
    prometheus: str, start: datetime, end: datetime, namespaces: Sequence[str] = ()
) -> Iterator[Row]:
    base = f"{prometheus.rstrip('/')}/api/v1"
    yield from _samples(base, f'__name__=~"{METRICS}"', start, end, STEP_SECONDS)
    if own := _select_own(base, end, namespaces):
        yield from _samples(base, own, start, end, OWN_STEP_SECONDS)


def _select_own(base: str, end: datetime, namespaces: Sequence[str]) -> str:
    """Select what applications count themselves. If it is too much, leave out the longest lists."""
    chosen = f'__name__=~".+", __name__!~"{MACHINERY}"'
    if namespaces:
        # Not every metric has a namespace.
        chosen += f', namespace=~"{"|".join(namespaces)}|"'
    query = {"query": f"count by (__name__) ({{{chosen}}})", "time": end.timestamp()}
    found = _get(f"{base}/query?{urlencode(query)}")["result"]
    lengths = {series["metric"]["__name__"]: int(series["value"][1]) for series in found}
    total, left_out = sum(lengths.values()), []
    for name in sorted(lengths, key=lambda name: lengths[name], reverse=True):
        if total <= MOST_SERIES:
            break
        total -= lengths[name]
        left_out.append(name)
    if left_out:
        chosen += f', __name__!~"{"|".join(left_out)}"'
    return chosen if total else ""


def _samples(base: str, chosen: str, start: datetime, end: datetime, step: int) -> Iterator[Row]:
    query = {
        "query": f"{{{chosen}}}",
        "start": start.timestamp(),
        "end": end.timestamp(),
        "step": step,
    }
    for series in _get(f"{base}/query_range?{urlencode(query)}")["result"]:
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
    yield from _get(f"{prometheus.rstrip('/')}/api/v1/alerts")["alerts"]


def read_spans(jaeger: str, start: datetime, end: datetime) -> Iterator[Row]:
    base = jaeger.rstrip("/")
    seen = set()
    for service in _get(f"{base}/api/services") or []:
        query = {
            "service": service,
            "start": int(start.timestamp() * 1e6),
            "end": int(end.timestamp() * 1e6),
            "limit": MOST_TRACES,
        }
        for trace in _get(f"{base}/api/traces?{urlencode(query)}") or []:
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


def _get(url: str, pauses: Sequence[float] = PAUSES) -> Any:
    """A busy server may turn a request away, so ask again before giving up."""
    address = url.split("/api/")[0]
    try:
        with urlopen(url, timeout=SECONDS) as reply:
            return json.load(reply)["data"]
    except (KeyError, TypeError) as error:
        raise ClusterError(f"{address} is something else, by its answer") from error
    except (OSError, HTTPException, ValueError) as error:
        if pauses:
            time.sleep(pauses[0])
            return _get(url, pauses[1:])
        raise ClusterError(f"{address} did not answer: {error}") from error
