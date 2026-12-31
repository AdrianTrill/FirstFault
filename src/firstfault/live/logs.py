"""Reads the logs of a cluster's pods, as far back as the period goes."""

import re
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial

from firstfault.live.history import plain_time
from firstfault.live.kubectl import ClusterError, Json, Kubectl
from firstfault.live.telemetry import Row

# A single line can explain an outage, so every log is read from the start of the period. Only the
# pods that wrote more lines than this have to share the lines that fit into memory.
LINES_PER_POD = 3000
SHARED_LINES = 600_000
# How many logs to read at once.
READERS = 8
SEVERITY = re.compile(r"\b(fatal|panic|error|warn|info|debug)", re.IGNORECASE)
# All real lines start with a time. Anything else is what kubectl or the node says instead of a log.
DATED = re.compile(r"\d{4}-\d\d-\d\dT\S+( |$)")


@dataclass(frozen=True)
class Log:
    pod: Json
    lines: list[str]
    # True if the pod wrote more in the period than was read.
    cut: bool = False
    # Why the log can't be read, although the pod runs. It is a fact about the cluster, too.
    problem: str = ""

    @property
    def name(self) -> str:
        metadata = self.pod["metadata"]
        return f"{metadata.get('namespace', '')}/{metadata['name']}"

    @property
    def start(self) -> str:
        return plain_time(self.lines[0].partition(" ")[0])

    def rows(self, workload: str) -> Iterator[Row]:
        for line in self.lines:
            time, _, text = line.partition(" ")
            # Of a progress bar, a terminal only shows the last state.
            message = text.rstrip("\r").rpartition("\r")[2]
            severity = SEVERITY.search(message[:200])
            yield {
                "Timestamp": plain_time(time),
                "ServiceName": workload,
                "k8s_namespace": self.pod["metadata"].get("namespace", ""),
                "k8s_pod_name": self.pod["metadata"]["name"],
                "SeverityText": severity.group().upper() if severity else "",
                "Body": message,
                "TraceId": "",
            }


def read_logs(kubectl: Kubectl, pods: Sequence[Json], minutes: int) -> Iterator[Log]:
    with ThreadPoolExecutor(READERS) as readers:
        newest = [*readers.map(partial(_read, kubectl, minutes, LINES_PER_POD), pods)]
        long = sum(len(log.lines) >= LINES_PER_POD for log in newest)
        share = max(LINES_PER_POD, SHARED_LINES // max(long, 1))

        def complete(log: Log) -> Log:
            if len(log.lines) < LINES_PER_POD:
                return log
            longer = _read(kubectl, minutes, share, log.pod).lines
            return Log(log.pod, longer or log.lines, cut=not longer or len(longer) >= share)

        yield from readers.map(complete, newest)


def _read(kubectl: Kubectl, minutes: int, lines: int, pod: Json) -> Log:
    metadata, status = pod["metadata"], pod.get("status") or {}
    statuses = [
        *(status.get("initContainerStatuses") or []),
        *(status.get("containerStatuses") or []),
    ]
    restarted = any(each.get("restartCount") for each in statuses)
    found: list[str] = []
    problem = ""
    for previous in (True, False) if restarted else (False,):
        try:
            text = kubectl.logs(
                metadata.get("namespace", ""),
                metadata["name"],
                minutes=minutes,
                lines=lines,
                previous=previous,
            )
        except ClusterError as error:
            text = str(error)
        for line in text.split("\n"):
            if DATED.match(line):
                found.append(line)
            # A container that hasn't started has no log. Its state and its events say why.
            elif line and not previous and "waiting to start" not in line and _runs(statuses):
                # The address of the log comes first. Like the pod's name, it is always different.
                reason = line.removeprefix("error: ").rpartition('": ')[2]
                problem = reason.replace(metadata["name"], "(its name)")
    return Log(pod, found, problem=problem)


def _runs(statuses: Sequence[Json]) -> bool:
    return any("running" in (status.get("state") or {}) for status in statuses)
