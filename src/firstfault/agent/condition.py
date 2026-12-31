"""Says what doesn't work right now, as Kubernetes itself reports it, without a model."""

import json
import re
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from typing import Any

import duckdb
from pydantic import BaseModel

from firstfault.agent.graph import owner_of

LATEST = """
    SELECT kind, namespace, name, row_id, body FROM objects QUALIFY row_number() OVER (
        PARTITION BY kind, namespace, name ORDER BY seen_at DESC, row_id DESC) = 1
    ORDER BY namespace, kind, name
"""
# These conditions are good news if they are true. Of all others, such as MemoryPressure, the
# opposite holds, but only nodes have those.
GOOD = ("Ready", "Available", "Progressing", "AbleToScale", "ScalingActive", "Healthy", "Synced")
# How Kubernetes writes amounts, such as 500m, 2Gi or 3.
AMOUNT = re.compile(r"([\d.]+)(m|[kMGTPE]i?|)")
UNITS = {"m": 1e-3, "": 1.0} | {
    f"{letter}{binary}": (1024 if binary else 1000) ** power
    for power, letter in enumerate("kMGTPE", 1)
    for binary in ("", "i")
}
# Every control plane has this one.
USUAL_TAINT = "node-role.kubernetes.io/control-plane"
LONGEST = 300

type Json = dict[str, Any]


class Trouble(BaseModel, frozen=True):
    """An object that doesn't work, and the row that says so."""

    entity: str
    # The workload that a pod belongs to.
    owner: str | None
    ref: str
    text: str


def find_troubles(connection: duckdb.DuckDBPyConnection) -> list[Trouble]:
    rows = connection.execute(LATEST).fetchall()
    objects = {(kind, namespace, name): json.loads(body) for kind, namespace, name, _, body in rows}
    return [
        Trouble(
            entity=f"{namespace or 'cluster'}/{kind}/{name}",
            owner=owner_of(namespace, body, objects) if kind == "Pod" else None,
            ref=f"objects:{row_id}",
            text=_short("; ".join(found)),
        )
        for (kind, namespace, name, row_id, _), body in zip(rows, objects.values(), strict=True)
        if (found := [*_troubles(kind, body)])
    ]


def _troubles(kind: str, body: Json) -> Iterator[str]:
    metadata, status = body.get("metadata") or {}, body.get("status") or {}
    if since := metadata.get("deletionTimestamp"):
        held = (
            f", held back by {', '.join(finalizers)}"
            if (finalizers := metadata.get("finalizers"))
            else ""
        )
        yield f"is being deleted since {since}{held}"
    match kind:
        case "Pod":
            yield from _pod(status)
            return
        case "Deployment" | "StatefulSet":
            wanted = body["spec"].get("replicas", 1)
            ready = status.get("readyReplicas", 0)
            if wanted == 0:
                yield "is scaled to 0"
            elif ready < wanted:
                yield f"{ready} of {wanted} pods ready"
        case "DaemonSet":
            wanted, ready = status.get("desiredNumberScheduled", 0), status.get("numberReady", 0)
            if ready < wanted or not wanted:
                yield f"{ready} of {wanted} pods ready"
        case "Job" if status.get("failed"):
            yield f"{status['failed']} pods failed"
        case "CronJob" if body["spec"].get("suspend"):
            yield "is suspended"
        case "PersistentVolumeClaim" if status.get("phase") != "Bound":
            yield f"is {status.get('phase')}"
        case "PersistentVolume" if status.get("phase") in ("Failed", "Released"):
            yield f"is {status['phase']}"
        case "Secret" if (end := body.get("certificateValidUntil", "")) and _is_over(end):
            yield f"its certificate expired on {end}"
        case "Node":
            yield from _node(body)
        case "ResourceQuota":
            yield from _quota(status)
        case "EndpointSlice":
            yield from _endpoints(body)
    yield from _conditions(kind, status)


def _pod(status: Json) -> Iterator[str]:
    if status.get("phase") == "Succeeded":
        return
    if reason := status.get("reason"):
        yield f"{reason}: {status.get('message', '')}"
    for condition in status.get("conditions") or []:
        if condition["type"] == "PodScheduled" and condition["status"] == "False":
            yield f"can't be scheduled: {condition.get('message', '')}"
    starting = [*(status.get("initContainerStatuses") or [])]
    for container in [*starting, *(status.get("containerStatuses") or [])]:
        yield from _container(container, starts=container in starting)


def _container(container: Json, *, starts: bool) -> Iterator[str]:
    name, state = container["name"], container.get("state") or {}
    if waiting := state.get("waiting"):
        message = f": {waiting['message']}" if waiting.get("message") else ""
        yield f"{name} is waiting, {waiting.get('reason', '')}{message}"
    elif (ended := state.get("terminated")) and ended.get("exitCode"):
        yield f"{name} ended with {_exit(ended)}"
    elif "running" in state and not container.get("ready"):
        yield (
            f"{name} is still running, and the pod waits for it"
            if starts
            else (f"{name} runs, but isn't ready")
        )
    if (restarts := container.get("restartCount")) and not container.get("ready"):
        last = (container.get("lastState") or {}).get("terminated")
        yield f"it restarted {restarts} times" + (f", last after {_exit(last)}" if last else "")


def _exit(ended: Json) -> str:
    message = f": {ended['message']}" if ended.get("message") else ""
    return (
        f"exit code {ended.get('exitCode')}, {ended.get('reason', '')}, "
        f"at {ended.get('finishedAt', '')}{message}"
    )


def _is_over(moment: str) -> bool:
    try:
        return datetime.fromisoformat(moment) < datetime.now(UTC)
    except ValueError:
        return False


def _node(body: Json) -> Iterator[str]:
    spec = body.get("spec") or {}
    if spec.get("unschedulable"):
        yield "takes no new pods, because it is cordoned"
    for taint in spec.get("taints") or []:
        if taint["key"] != USUAL_TAINT:
            yield f"has the taint {taint['key']}={taint.get('value', '')}:{taint['effect']}"


def _quota(status: Json) -> Iterator[str]:
    used = status.get("used") or {}
    for what, limit in (status.get("hard") or {}).items():
        if what in used and amount(used[what]) >= amount(limit):
            yield f"is used up: {what} {used[what]} of {limit}"


def amount(text: str) -> float:
    """Read an amount as Kubernetes writes it. Anything else counts as nothing."""
    match = AMOUNT.fullmatch(str(text))
    return float(match[1]) * UNITS[match[2]] if match else 0.0


def _endpoints(body: Json) -> Iterator[str]:
    """A service has these for the pods that it sends traffic to."""
    service = (body["metadata"].get("labels") or {}).get("kubernetes.io/service-name", "")
    endpoints = body.get("endpoints") or []
    ready = [each for each in endpoints if (each.get("conditions") or {}).get("ready", True)]
    if not ready:
        yield (
            f"Service {service} has no pod that is ready"
            if endpoints
            else f"Service {service} matches no pod"
        )


def _conditions(kind: str, status: Json) -> Iterator[str]:
    for condition in _dicts(status.get("conditions")):
        name, holds = condition.get("type", ""), condition.get("status")
        bad = holds != "True" if name in GOOD else holds == "True" and _is_bad(kind, name)
        # An autoscaler also says so when it would like to go below its minimum.
        if bad and condition.get("reason") != "TooFewReplicas":
            why = [condition.get("reason"), condition.get("message")]
            yield ": ".join([f"{name} is {holds}", *filter(None, why)])


def _is_bad(kind: str, name: str) -> bool:
    return kind == "Node" or name in ("Failed", "ReplicaFailure", "ScalingLimited")


def _dicts(items: object) -> Iterable[Json]:
    """Custom resources may use the same words for something else."""
    return [each for each in items if isinstance(each, dict)] if isinstance(items, list) else []


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= LONGEST else f"{text[:LONGEST]}..."
