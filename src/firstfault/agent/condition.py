"""Says what doesn't work right now, as Kubernetes itself reports it, without a model."""

import json
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from datetime import UTC, datetime
from typing import Any

import duckdb
from pydantic import BaseModel

from firstfault.agent.graph import owner_of
from firstfault.data.changes import LAST_SEEN

# Everything that still exists, as it was last seen.
LATEST = f"""
    SELECT * FROM (
        SELECT kind, namespace, name, row_id, body FROM objects QUALIFY row_number() OVER (
            PARTITION BY kind, namespace, name ORDER BY seen_at DESC, row_id DESC) = 1)
    WHERE json_extract(body, '$.{LAST_SEEN}') IS NULL ORDER BY namespace, kind, name
"""
# These conditions are good news if they are true, and those are bad news.
GOOD = ("Available", "AbleToScale", "ScalingActive", "Healthy", "Synced")
BAD = ("Failed", "ReplicaFailure", "ScalingLimited", "Degraded", "Stalled", "NotReady")
# How Kubernetes writes amounts, such as 500m, 2Gi or 3.
AMOUNT = re.compile(r"([\d.]+)(m|k|[KMGTPE]i|[MGTPE]|)")
UNITS = (
    {"m": 1e-3, "": 1.0, "k": 1e3}
    | {letter: 1000.0**power for power, letter in enumerate("MGTPE", 2)}
    | {f"{letter}i": 1024.0**power for power, letter in enumerate("KMGTPE", 1)}
)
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
    refs = {(kind, namespace, name): f"objects:{row}" for kind, namespace, name, row, _ in rows}
    # The failed attempts of a job don't matter any more once it is complete.
    done = {
        body["metadata"].get("uid") for key, body in objects.items() if _is_complete(key[0], body)
    }
    own = [
        Trouble(
            entity=f"{namespace or 'cluster'}/{kind}/{name}",
            owner=owner_of(namespace, body, objects) if kind == "Pod" else None,
            ref=refs[kind, namespace, name],
            text=_short("; ".join(found)),
        )
        for (kind, namespace, name), body in objects.items()
        if not any(
            owner.get("uid") in done for owner in body["metadata"].get("ownerReferences") or []
        )
        and (found := [*_troubles(kind, body)])
    ]
    return [*own, *_services_without_pods(objects, refs)]


def _is_complete(kind: str, body: Json) -> bool:
    succeeded = (body.get("status") or {}).get("succeeded") or 0
    return kind == "Job" and succeeded >= (body["spec"].get("completions") or 1)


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
            yield from _pod(body.get("spec") or {}, status)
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
        case "Job" if status.get("failed") and not status.get("succeeded"):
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
    yield from _conditions(kind, status)


def _pod(spec: Json, status: Json) -> Iterator[str]:
    if status.get("phase") == "Succeeded":
        return
    if reason := status.get("reason"):
        yield f"{reason}: {status.get('message', '')}"
    conditions = {each.get("type"): each for each in _dicts(status.get("conditions"))}
    scheduled, ready = conditions.get("PodScheduled", {}), conditions.get("Ready", {})
    if scheduled.get("status") == "False":
        yield f"can't be scheduled: {scheduled.get('message', '')}"
    starting = [*(status.get("initContainerStatuses") or [])]
    containers = [*starting, *(status.get("containerStatuses") or [])]
    found = [text for each in containers for text in _container(each, starts=each in starting)]
    yield from found
    if found or scheduled.get("status") == "False":
        return
    node = spec.get("nodeName")
    if not containers and status.get("phase") == "Pending":
        scheduler = spec.get("schedulerName", "")
        yield (
            f"nothing of it has started on node {node}"
            if node
            else f"has no node yet, and its scheduler {scheduler} doesn't say why"
        )
    # This happens if its node is lost.
    elif ready.get("status") == "False" and all(each.get("ready") for each in containers):
        why = filter(None, [ready.get("reason"), ready.get("message")])
        yield ": ".join([f"isn't ready on node {node}", *why])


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


def _services_without_pods(
    objects: Mapping[tuple[str, str, str], Json], refs: Mapping[tuple[str, str, str], str]
) -> Iterator[Trouble]:
    """A service lists the pods that it sends traffic to in one or more slices."""
    slices: defaultdict[tuple[str, str], list[tuple[str, str, str]]] = defaultdict(list)
    for key, body in objects.items():
        service = (body["metadata"].get("labels") or {}).get("kubernetes.io/service-name")
        if key[0] == "EndpointSlice" and service:
            slices[key[1], service].append(key)
    for (namespace, service), own in slices.items():
        ends = [end for key in own for end in objects[key].get("endpoints") or []]
        if not any((end.get("conditions") or {}).get("ready") is not False for end in ends):
            yield Trouble(
                entity=f"{namespace}/Service/{service}",
                owner=None,
                ref=refs[own[0]],
                text="has no pod that is ready" if ends else "matches no pod",
            )


def _conditions(kind: str, status: Json) -> Iterator[str]:
    for condition in _dicts(status.get("conditions")):
        name, holds = condition.get("type") or "", condition.get("status")
        bad = holds != "True" if _is_good(kind, name) else holds == "True" and _is_bad(kind, name)
        bad = bad or condition.get("reason") == "ProgressDeadlineExceeded"
        # An autoscaler also says so when it would like to go below its minimum.
        if bad and condition.get("reason") != "TooFewReplicas":
            why = [condition.get("reason"), condition.get("message")]
            yield ": ".join([f"{name} is {holds}", *filter(None, why)])


def _is_good(kind: str, name: str) -> bool:
    # When an operator is done, it isn't progressing any more. A deployment that isn't is stuck.
    is_ready = name.endswith("Ready") and name not in BAD
    return name in GOOD or is_ready or (name, kind) == ("Progressing", "Deployment")


def _is_bad(kind: str, name: str) -> bool:
    return kind == "Node" or name in BAD


def _dicts(items: object) -> Iterable[Json]:
    """Custom resources may use the same words for something else."""
    return [each for each in items if isinstance(each, dict)] if isinstance(items, list) else []


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= LONGEST else f"{text[:LONGEST]}..."
