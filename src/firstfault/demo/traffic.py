"""Simulates the requests to the made-up shop, and what they leave in traces, logs and metrics."""

from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from random import Random

from firstfault.demo.story import (
    BROKEN,
    END,
    MEMORY_LIMIT,
    NAMESPACE,
    NODE,
    OUT_OF_MEMORY,
    RECOVERED,
    SERVICES,
    START,
    WRONG_BANK,
    pod_at,
)
from firstfault.live.telemetry import Row

PER_MINUTE = 120
PAGES = {"POST /checkout": 1, "GET /cart": 3, "GET /search": 2}
# Who answers a request, how many milliseconds that takes, and what else it needs.
WORK: dict[str, tuple[str, float, tuple[str, ...]]] = {
    "POST /checkout": ("web", 30, ("PlaceOrder",)),
    "GET /cart": ("web", 20, ("GetCart",)),
    "GET /search": ("web", 25, ("Search",)),
    "PlaceOrder": ("checkout", 25, ("GetCart", "Charge")),
    "Charge": ("payment", 20, ("Transfer",)),
    "Transfer": ("bank", 60, ()),
    "GetCart": ("cart", 12, ()),
    "Search": ("search", 45, ()),
}
GIVES_UP_AFTER = 5000
BUCKETS = (25, 50, 100, 200, 400, 800, 1600, 3200, 6400, 12800)
SAMPLE = timedelta(seconds=30)
CPU = "node_namespace_pod_container:container_cpu_usage_seconds_total:sum_irate"


@dataclass(frozen=True)
class Call:
    service: str
    name: str
    time: datetime
    ms: float
    error: str
    trace: str
    span: str
    parent: str


@dataclass
class Traffic:
    """The same requests every time, because the random numbers always start the same way."""

    random: Random = field(default_factory=lambda: Random(7))
    calls: list[Call] = field(default_factory=list)

    def run(self) -> list[Call]:
        minutes = int((END - START) / timedelta(minutes=1))
        for number in range(minutes * PER_MINUTE):
            time = START + timedelta(minutes=(number + self.random.random()) / PER_MINUTE)
            [page] = self.random.choices([*PAGES], [*PAGES.values()])
            self._answer(page, time, f"{number:032x}")
        return sorted(self.calls, key=lambda call: call.time)

    def _answer(self, name: str, time: datetime, trace: str, parent: str = "") -> tuple[float, str]:
        """Answer one request with everything it needs, and return how long it took."""
        service, work, needs = WORK[name]
        span = f"{self.random.getrandbits(64):016x}"
        ms = work * self.random.lognormvariate(0, 0.35)
        error = ""
        if name == "Search" and time < OUT_OF_MEMORY:
            # Its memory fills up, and it gets slower.
            ms *= 1 + 5 * ((time - START) / (OUT_OF_MEMORY - START)) ** 4
        if name == "Search" and OUT_OF_MEMORY <= time < RECOVERED:
            error = "search is not ready"
        elif name == "Charge" and time >= BROKEN:
            ms += GIVES_UP_AFTER
            error = f"POST {WRONG_BANK}/transfer: connection refused, gave up after 3 attempts"
        else:
            for need in needs:
                took, problem = self._answer(
                    need, time + timedelta(milliseconds=ms), trace, parent=span
                )
                ms += took
                error = error or (problem and f"{WORK[need][0]} answered with error 502")
        self.calls.append(Call(service, name, time, ms, error, trace, span, parent))
        return ms, error


def spans(calls: Sequence[Call]) -> Iterator[Row]:
    for call in calls:
        yield {
            "Timestamp": _format(call.time),
            "TraceId": call.trace,
            "SpanId": call.span,
            "ParentSpanId": call.parent,
            "ServiceName": call.service,
            "SpanName": call.name,
            "SpanKind": "Server",
            "Duration": round(call.ms * 1e6),
            "StatusCode": "Error" if call.error else "Unset",
            "StatusMessage": call.error,
            "SpanAttributes": {},
        }


def logs(calls: Sequence[Call]) -> Iterator[Row]:
    yield _log("payment", BROKEN, "INFO", f"payment is ready, using the bank at {WRONG_BANK}")
    for call in calls:
        done = call.time + timedelta(milliseconds=call.ms)
        text = f"{call.name} failed: {call.error}" if call.error else f"{call.name} ok"
        severity = "ERROR" if call.error else "INFO"
        yield _log(call.service, done, severity, f"{text} after {call.ms:.0f} ms", call.trace)


def _log(service: str, time: datetime, severity: str, text: str, trace: str = "") -> Row:
    return {
        "Timestamp": _format(time),
        "ServiceName": service,
        "k8s_namespace": NAMESPACE,
        "k8s_pod_name": pod_at(service, time),
        "SeverityText": severity,
        "Body": text,
        "TraceId": trace,
    }


def metrics(calls: Sequence[Call]) -> Iterator[Row]:
    """Prometheus only knows totals, so these are counted up from the start."""
    random = Random(7)
    waiting = list(calls)
    in_bucket: Counter[tuple[str, float]] = Counter()
    with_status: Counter[tuple[str, str]] = Counter()
    samples = int((END - START) / SAMPLE)
    for time in (START + number * SAMPLE for number in range(1, samples + 1)):
        while waiting and waiting[0].time < time:
            call = waiting.pop(0)
            in_bucket.update((call.service, top) for top in BUCKETS if call.ms <= top)
            in_bucket[call.service, float("inf")] += 1
            status = "STATUS_CODE_ERROR" if call.error else "STATUS_CODE_UNSET"
            with_status[call.service, status] += 1
        for (service, top), count in in_bucket.items():
            limit = "+Inf" if top == float("inf") else str(top)
            name = "traces_span_metrics_duration_milliseconds_bucket"
            yield _metric(name, time, count, service, bucket_le=limit)
        for (service, status), count in with_status.items():
            yield _metric("traces_span_metrics_calls_total", time, count, service, status)
        for service in SERVICES:
            cores, megabytes = _use(service, time)
            cores *= random.uniform(0.85, 1.15)
            yield _metric(CPU, time, round(cores, 4), pod=pod_at(service, time))
            name = "container_memory_working_set_bytes"
            yield _metric(name, time, round(megabytes * 2**20), pod=pod_at(service, time))


def _use(service: str, time: datetime) -> tuple[float, float]:
    """How many cores and megabytes a service uses."""
    usual = SERVICES[service]
    if service == "search" and time < OUT_OF_MEMORY:
        share = (time - START) / (OUT_OF_MEMORY - START)
        return usual.cores * (1 + share), usual.megabytes + share * (MEMORY_LIMIT - usual.megabytes)
    if service == "bank" and time >= BROKEN:
        return usual.cores / 10, usual.megabytes
    return usual.cores, usual.megabytes


def _metric(
    name: str,
    time: datetime,
    value: float,
    service: str = "",
    status: str = "",
    pod: str = "",
    bucket_le: str = "",
) -> Row:
    return {
        "timestamp": _format(time),
        "metric_name": name,
        "value": value,
        "pod_name": pod,
        "service_name": service,
        "namespace": NAMESPACE,
        "status_code": status,
        "bucket_le": bucket_le,
        "tags": {"node": NODE} if pod else {},
    }


def _format(time: datetime) -> str:
    return time.isoformat(sep=" ", timespec="microseconds")
