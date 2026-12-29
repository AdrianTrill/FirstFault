"""The Kubernetes objects, events and alerts of the made-up shop."""

from collections.abc import Iterator, Mapping
from datetime import datetime, timedelta
from typing import Any

from firstfault.demo.story import (
    ADDRESS_EDITED,
    BANNER,
    BANNER_EDITED,
    BROKEN,
    END,
    MEMORY_LIMIT,
    NAMESPACE,
    NEW_BANNER,
    NEW_PAYMENT_POD,
    NODE,
    OUT_OF_MEMORY,
    RECOVERED,
    SERVICES,
    START,
    WRONG_BANK,
)

type Json = dict[str, Any]

LONG_AGO = START - timedelta(days=30)


def objects() -> Iterator[tuple[datetime, Json]]:
    """Every object as it was at the start, and again at the end if it had changed."""
    yield START, {"kind": "Node", "metadata": {"name": NODE}, "status": {"capacity": {"cpu": "4"}}}
    yield START, _object("ConfigMap", "web-banner", data={"text": BANNER})
    yield END, _object("ConfigMap", "web-banner", edited=BANNER_EDITED, data={"text": NEW_BANNER})
    for name, service in SERVICES.items():
        port = {"port": 8080, "targetPort": 8080}
        yield START, _object("Service", name, spec={"selector": {"app": name}, "ports": [port]})
        yield START, _deployment(name, service.environment)
        yield START, _replica_set(name, service.pod)
        yield START, _pod(name, service.pod)
    yield END, _deployment("payment", {"BANK_URL": WRONG_BANK}, edited=ADDRESS_EDITED)
    yield END, _replica_set("payment", NEW_PAYMENT_POD, created=ADDRESS_EDITED)
    yield END, _pod("payment", NEW_PAYMENT_POD, created=ADDRESS_EDITED)
    yield END, _pod("search", SERVICES["search"].pod, ran_out_of_memory=True)


def events() -> Iterator[Json]:
    second = timedelta(seconds=1)
    old, new = SERVICES["payment"].pod, NEW_PAYMENT_POD
    search = SERVICES["search"].pod
    steps = [
        (OUT_OF_MEMORY, "Warning", "Node", NODE, "OOMKilling", "Memory limit hit: killed search"),
        (OUT_OF_MEMORY + 5 * second, "Normal", "Pod", search, "Created", "Created container"),
        (OUT_OF_MEMORY + 6 * second, "Normal", "Pod", search, "Started", "Started container"),
        (
            OUT_OF_MEMORY + 12 * second,
            "Warning",
            "Pod",
            search,
            "Unhealthy",
            "Readiness probe failed: connection refused",
        ),
        (
            ADDRESS_EDITED,
            "Normal",
            "Deployment",
            "payment",
            "ScalingReplicaSet",
            f"Scaled up replica set {_owner(new)} from 0 to 1",
        ),
        (ADDRESS_EDITED + 2 * second, "Normal", "Pod", new, "Created", "Created container"),
        (ADDRESS_EDITED + 3 * second, "Normal", "Pod", new, "Started", "Started container"),
        (
            BROKEN,
            "Normal",
            "Deployment",
            "payment",
            "ScalingReplicaSet",
            f"Scaled down replica set {_owner(old)} from 1 to 0",
        ),
        (BROKEN, "Normal", "Pod", old, "Killing", "Stopping container payment"),
    ]
    for time, type_, kind, name, reason, message in steps:
        yield {
            "type": type_,
            "reason": reason,
            "message": message,
            "lastTimestamp": _stamp(time),
            "involvedObject": {
                "kind": kind,
                "name": name,
                "namespace": "" if kind == "Node" else NAMESPACE,
            },
        }


def alerts_at(time: datetime) -> list[Json]:
    minute = timedelta(minutes=1)
    known = [
        (START - minute, END, "none", "Watchdog", "", "Always fires, to test the alerting"),
        (OUT_OF_MEMORY, RECOVERED + 5 * minute, "warning", "PodRestarted", "search", "restarted"),
        (BROKEN + 2 * minute, END, "critical", "HighErrorRate", "checkout", "fails every request"),
        (BROKEN + 3 * minute, END, "critical", "HighErrorRate", "web", "fails 1 of 6 requests"),
        (
            BROKEN + 5 * minute,
            END,
            "warning",
            "NoRequests",
            "bank",
            "has had no requests for 5 min",
        ),
    ]
    return [
        {
            "labels": {"alertname": name, "severity": severity}
            | ({"namespace": NAMESPACE, "service_name": service} if service else {}),
            "annotations": {"description": f"{service} {text}".strip()},
            "activeAt": _stamp(start),
        }
        for start, end, severity, name, service, text in known
        if start <= time <= end
    ]


def _deployment(name: str, environment: Mapping[str, str], edited: datetime | None = None) -> Json:
    variables = [{"name": key, "value": value} for key, value in environment.items()]
    limits = {"memory": f"{MEMORY_LIMIT}Mi"}
    container = {"name": name, "env": variables, "resources": {"limits": limits}}
    pod: Json = {"containers": [container]}
    if name == "web":
        pod["volumes"] = [{"name": "banner", "configMap": {"name": "web-banner"}}]
    template = {"metadata": {"labels": {"app": name}}, "spec": pod}
    return _object("Deployment", name, edited=edited, spec={"replicas": 1, "template": template})


def _replica_set(name: str, pod: str, created: datetime = LONG_AGO) -> Json:
    return _object("ReplicaSet", _owner(pod), created=created, owner=("Deployment", name), spec={})


def _pod(
    name: str, pod: str, created: datetime = LONG_AGO, ran_out_of_memory: bool = False
) -> Json:
    status: Json = {"name": name, "ready": True, "restartCount": int(ran_out_of_memory)}
    if ran_out_of_memory:
        terminated = {"reason": "OOMKilled", "exitCode": 137, "finishedAt": _stamp(OUT_OF_MEMORY)}
        status["lastState"] = {"terminated": terminated}
    return _object(
        "Pod",
        pod,
        created=created,
        owner=("ReplicaSet", _owner(pod)),
        spec={"nodeName": NODE},
        status={"phase": "Running", "containerStatuses": [status]},
    )


def _object(
    kind: str,
    name: str,
    created: datetime = LONG_AGO,
    edited: datetime | None = None,
    owner: tuple[str, str] | None = None,
    **body: Any,
) -> Json:
    metadata: Json = {
        "name": name,
        "namespace": NAMESPACE,
        "creationTimestamp": _stamp(created),
        "managedFields": [{"manager": "kubectl-edit", "time": _stamp(edited)}] if edited else [],
    }
    if owner:
        metadata["ownerReferences"] = [{"kind": owner[0], "name": owner[1]}]
    return {"kind": kind, "metadata": metadata, **body}


def _owner(pod: str) -> str:
    return pod.rsplit("-", 1)[0]


def _stamp(time: datetime) -> str:
    return f"{time.isoformat()}Z"
