"""What doesn't work in a cluster, as its own objects say."""

import json
from typing import Any

import duckdb
import pytest

from firstfault.agent.condition import find_troubles

type Json = dict[str, Any]


def body(kind: str, spec: Json | None = None, status: Json | None = None, **metadata: Any) -> Json:
    return {
        "kind": kind,
        "metadata": {"name": "web", "namespace": "shop", **metadata},
        "spec": spec or {},
        "status": status or {},
    }


def container(state: Json, **rest: Any) -> Json:
    return {"containerStatuses": [{"name": "web", "ready": False, "state": state, **rest}]}


KILLED = {"exitCode": 137, "reason": "OOMKilled", "finishedAt": "12:00"}
BROKEN = [
    (body("Deployment", {"replicas": 2}, {"readyReplicas": 1}), "1 of 2 pods ready"),
    (body("Deployment", {"replicas": 0}), "is scaled to 0"),
    (
        body("StatefulSet", {}, {"conditions": [{"type": "Available", "status": "False"}]}),
        "0 of 1 pods ready; Available is False",
    ),
    (body("DaemonSet", {}, {"desiredNumberScheduled": 0}), "0 of 0 pods ready"),
    (
        body(
            "Pod",
            status=container(
                {"waiting": {"reason": "CrashLoopBackOff"}},
                restartCount=3,
                lastState={"terminated": KILLED},
            ),
        ),
        "web is waiting, CrashLoopBackOff; it restarted 3 times, "
        "last after exit code 137, OOMKilled, at 12:00",
    ),
    (body("Pod", status=container({"running": {}})), "web runs, but isn't ready"),
    (
        body(
            "Pod",
            status={
                "conditions": [{"type": "PodScheduled", "status": "False", "message": "no room"}]
            },
        ),
        "can't be scheduled: no room",
    ),
    (body("PersistentVolumeClaim", {}, {"phase": "Pending"}), "is Pending"),
    (body("Job", {}, {"failed": 2}), "2 pods failed"),
    (body("CronJob", {"suspend": True}), "is suspended"),
    (
        body(
            "Node",
            {"unschedulable": True, "taints": [{"key": "gpu", "effect": "NoSchedule"}]},
            {"conditions": [{"type": "DiskPressure", "status": "True", "reason": "Full"}]},
        ),
        "takes no new pods, because it is cordoned; has the taint gpu=:NoSchedule; "
        "DiskPressure is True: Full",
    ),
    (
        body("ResourceQuota", {}, {"hard": {"memory": "1Gi"}, "used": {"memory": "1024Mi"}}),
        "is used up: memory 1024Mi of 1Gi",
    ),
    (
        body(
            "Pod",
            {"nodeName": "n1"},
            {
                "conditions": [{"type": "Ready", "status": "False", "reason": "NodeLost"}],
                "containerStatuses": [{"name": "web", "ready": True, "state": {"running": {}}}],
            },
        ),
        "isn't ready on node n1: NodeLost",
    ),
    (
        body(
            "Pod",
            {"nodeName": "n1"},
            {"phase": "Pending", "conditions": [{"type": "PodScheduled", "status": "True"}]},
        ),
        "nothing of it has started on node n1",
    ),
    (
        body("ResourceQuota", {}, {"hard": {"memory": "1Mi"}, "used": {"memory": "1024Ki"}}),
        "is used up: memory 1024Ki of 1Mi",
    ),
    (
        body("ClusterOperator", {}, {"conditions": [{"type": "Degraded", "status": "True"}]}),
        "Degraded is True",
    ),
    (
        body(
            "Deployment",
            {"replicas": 0},
            {"conditions": [{"type": "Progressing", "status": "False"}]},
        ),
        "is scaled to 0; Progressing is False",
    ),
    (
        body("Secret") | {"certificateValidUntil": "2020-01-01T00:00:00Z"},
        "its certificate expired on 2020-01-01T00:00:00Z",
    ),
    (
        body("Route", {}, {"conditions": [{"type": "Ready", "status": "False", "reason": "X"}]}),
        "Ready is False: X",
    ),
    (
        body(
            "Rollout",
            {},
            {
                "conditions": [
                    {"type": "Progressing", "status": "False", "reason": "ProgressDeadlineExceeded"}
                ]
            },
        ),
        "Progressing is False: ProgressDeadlineExceeded",
    ),
    (
        body("Kafka", {}, {"conditions": [{"type": "NotReady", "status": "True"}]}),
        "NotReady is True",
    ),
    (
        body("Pod", {"schedulerName": "own"}, {"phase": "Pending"}),
        "has no node yet, and its scheduler own doesn't say why",
    ),
    (
        body("ConfigMap", deletionTimestamp="12:00", finalizers=["shop/keep"]),
        "is being deleted since 12:00, held back by shop/keep",
    ),
]
WORKING = [
    body("Deployment", {}, {"readyReplicas": 1}),
    body("Pod", status={"phase": "Succeeded", **container({"terminated": {"exitCode": 0}})}),
    body("PersistentVolumeClaim", {}, {"phase": "Bound"}),
    body("CronJob", {"suspend": False}),
    body(
        "Node",
        {"taints": [{"key": "node-role.kubernetes.io/control-plane", "effect": "NoSchedule"}]},
        {"conditions": [{"type": "DiskPressure", "status": "False"}]},
    ),
    body("Node", {}, {"conditions": [{"type": "KernelReady", "status": "True"}]}),
    body("ResourceQuota", {}, {"hard": {"cpu": "2"}, "used": {"cpu": "1500m"}}),
    body("ResourceQuota", {}, {"hard": {"memory": "1Mi"}, "used": {"memory": "1000Ki"}}),
    body("Job", {}, {"failed": 1, "succeeded": 1}),
    body("ClusterOperator", {}, {"conditions": [{"type": "Progressing", "status": "False"}]}),
    body("Secret") | {"certificateValidUntil": "2999-01-01T00:00:00Z"},
    body(
        "HorizontalPodAutoscaler",
        {},
        {"conditions": [{"type": "ScalingLimited", "status": "True", "reason": "TooFewReplicas"}]},
    ),
    # A custom resource may use the same words for something else.
    body("Survey", {}, {"conditions": "sunny"}),
    body("Survey", {}, {"conditions": [{"type": None, "status": "True"}]}),
    # The first step of a build is done, and the next one runs.
    body(
        "Pod",
        {"nodeName": "n1"},
        {
            "conditions": [{"type": "Ready", "status": "False", "reason": "ContainersNotReady"}],
            "containerStatuses": [
                {"name": "a", "ready": False, "state": {"terminated": {"exitCode": 0}}},
                {"name": "b", "ready": True, "state": {"running": {}}},
            ],
        },
    ),
]


def troubles(*objects: Json) -> list[tuple[str, str, str]]:
    with duckdb.connect() as connection:
        connection.execute(
            "CREATE TABLE objects (row_id INT, seen_at INT, kind TEXT, namespace TEXT, name TEXT,"
            " body TEXT)"
        )
        for number, each in enumerate(objects, 1):
            place = (each["metadata"]["namespace"], each["metadata"]["name"])
            row = [number, number, each["kind"], *place, json.dumps(each)]
            connection.execute("INSERT INTO objects VALUES (?, ?, ?, ?, ?, ?)", row)
        return [(found.entity, found.ref, found.text) for found in find_troubles(connection)]


@pytest.mark.parametrize(("broken", "text"), BROKEN)
def test_a_broken_object_says_what_is_wrong(broken: Json, text: str) -> None:
    assert troubles(broken) == [(f"shop/{broken['kind']}/web", "objects:1", text)]


@pytest.mark.parametrize("working", WORKING, ids=lambda each: str(each["kind"]))
def test_an_object_that_works_is_not_mentioned(working: Json) -> None:
    assert not troubles(working)


@pytest.mark.parametrize("completions", [1, 2])
def test_a_failed_attempt_is_forgotten_once_its_job_is_complete(completions: int) -> None:
    job = body("Job", {"completions": completions}, {"failed": 1, "succeeded": 1}, uid="job")
    status = container({"terminated": KILLED})
    attempt = body(
        "Pod",
        {},
        status,
        name="web-1",
        ownerReferences=[{"kind": "Job", "name": "web", "uid": "job"}],
    )

    assert len(troubles(job, attempt)) == completions - 1


def test_only_the_latest_version_counts() -> None:
    before = body("Deployment", {}, {"readyReplicas": 0})
    assert not troubles(before, body("Deployment", {}, {"readyReplicas": 1}))


@pytest.mark.parametrize(
    ("slices", "text"),
    [
        ([[]], "matches no pod"),
        ([[False, False]], "has no pod that is ready"),
        # A dual-stack service has two, and an old one can be left over.
        ([[], [False, True]], ""),
    ],
)
def test_a_service_needs_one_pod_that_is_ready(slices: list[list[bool]], text: str) -> None:
    objects = [
        body("EndpointSlice", labels={"kubernetes.io/service-name": "web"}, name=f"web-{number}")
        | {"endpoints": [{"conditions": {"ready": each}} for each in ready] or None}
        for number, ready in enumerate(slices)
    ]

    assert troubles(*objects) == ([("shop/Service/web", "objects:1", text)] if text else [])
