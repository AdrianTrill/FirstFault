"""A made-up cluster behind a stand-in for kubectl: someone gave web a wrong address for cart."""

import json
import os
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

type Json = dict[str, Any]

STAND_IN = """#!/usr/bin/env python3
import pathlib, sys
here = pathlib.Path(__file__).parent
with (here / "calls.txt").open("a") as calls:
    calls.write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "config":
    sys.exit(print("arn:made-up/shop"))
if sys.argv[1] == "api-resources":
    sys.exit(print((here / "extensions.txt").read_text()))
if sys.argv[2] == "secrets":
    sys.exit(print((here / "certificates.txt").read_text(), end=""))
if sys.argv[1] == "logs" and (here / "no-logs.txt").exists():
    sys.exit((here / "no-logs.txt").read_text())
name = "logs.txt" if sys.argv[1] == "logs" else sys.argv[2].split(",")[0] + ".json"
off_limits = (here / "off-limits.txt").read_text().split()
if "everything" in off_limits and "--all-namespaces" in sys.argv:
    name = "nothing.json"
text = (here / name).read_bytes().decode()
for option in sys.argv:
    if option.startswith("--tail="):
        text = "".join(text.splitlines(keepends=True)[-int(option.removeprefix("--tail=")) :])
print(text, end="")
problems = [f"Error from server (Forbidden): {kind} is forbidden: User x" for kind in off_limits]
problems += (here / "problems.txt").read_text().splitlines()
if sys.argv[1] == "get" and problems:
    # Like kubectl, it lists what it can, and then fails.
    sys.exit("\\n".join(problems))
"""
LONG_AGO, FIRST, EDIT = (
    f"{datetime.now(UTC) - timedelta(minutes=minutes):%Y-%m-%dT%H:%M:%SZ}"
    for minutes in (90, 40, 10)
)


class Cluster:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir()
        (folder / "kubectl").write_text(STAND_IN)
        (folder / "kubectl").chmod(0o755)
        self.show([deployment("web", 2), *replica_sets("web"), config_map("off", version="1")])
        self.refuse()
        self.fail("")
        self.extend({})
        (folder / "certificates.txt").write_text("")
        (folder / "nothing.json").write_text('{"items": []}')
        old = {"metadata": {"name": "web.0"}, "message": "Long ago", "lastTimestamp": LONG_AGO}
        event = {
            "kind": "Event",
            "metadata": {"name": "web.1"},
            "involvedObject": {"kind": "Pod", "name": "web-2-abc12", "namespace": "shop"},
            "type": "Warning",
            "reason": "Unhealthy",
            "message": "Readiness probe failed",
            "lastTimestamp": EDIT,
        }
        (folder / "events.json").write_text(json.dumps({"items": [old, event]}))
        # The node's clock is two hours ahead of UTC.
        local = datetime.fromisoformat(EDIT).astimezone(timezone(timedelta(hours=2)))
        (folder / "logs.txt").write_text(f"{local.isoformat()} ERROR cannot reach cart:81\n")

    def show(self, objects: list[Json]) -> None:
        pod = _object("Pod", "web-2-abc12", owner="web-2")
        (self.folder / "deployments.json").write_text(json.dumps({"items": [*objects, pod]}))

    def extend(self, objects: dict[str, list[Json]]) -> None:
        """Add custom resources, by the full name of their kind."""
        (self.folder / "extensions.txt").write_text("\n".join(["pods", "jobs.batch", *objects]))
        for name, items in objects.items():
            (self.folder / f"{name}.json").write_text(json.dumps({"items": items}))

    def refuse(self, *kinds: str) -> None:
        """Put some kinds off limits, or everything unless a namespace is named."""
        (self.folder / "off-limits.txt").write_text(" ".join(kinds))

    def fail(self, problem: str) -> None:
        """Let kubectl complain whenever it lists something."""
        (self.folder / "problems.txt").write_text(problem)

    def calls(self) -> list[str]:
        return (self.folder / "calls.txt").read_text().splitlines()

    def path(self) -> str:
        return f"{self.folder}{os.pathsep}{os.environ['PATH']}"


def plain(kind: str, name: str, **rest: Any) -> Json:
    return _object(kind, name) | rest


def deployment(name: str, revision: int) -> Json:
    body = _object("Deployment", name)
    body["spec"] = {"replicas": 1, "template": _template(revision)}
    return body


def replica_sets(name: str) -> list[Json]:
    sets = []
    for revision, created in ((1, FIRST), (2, EDIT)):
        body = _object("ReplicaSet", f"{name}-{revision}", created=created, owner=name)
        body["metadata"]["annotations"] = {"deployment.kubernetes.io/revision": str(revision)}
        body["spec"] = {"template": _template(revision)}
        body["spec"]["template"]["metadata"]["labels"]["pod-template-hash"] = str(revision)
        sets.append(body)
    return sets


def config_map(flag: str, version: str, edited: str = "") -> Json:
    body = _object("ConfigMap", "flags")
    body["metadata"]["resourceVersion"] = version
    body["data"] = {"checkout": flag, "api-token": "planted-secret"}
    if edited:
        body["metadata"]["managedFields"] = [
            {"manager": "kubectl-create", "time": FIRST, "fieldsV1": {"f:data": {".": {}}}},
            {"manager": "kubectl-edit", "time": edited, "fieldsV1": {"f:data": {"f:checkout": {}}}},
        ]
    return body


def _template(revision: int) -> Json:
    variables = [
        {"name": "CART_ADDR", "value": f"cart:8{revision - 1}"},
        {"name": "DB_PASSWORD", "value": f"planted-secret-{revision}"},
    ]
    return {
        "metadata": {"labels": {"app": "web"}},
        "spec": {"containers": [{"name": "web", "env": variables}]},
    }


def _object(kind: str, name: str, created: str = FIRST, owner: str = "") -> Json:
    metadata: Json = {
        "name": name,
        "namespace": "shop",
        "uid": name,
        "resourceVersion": "1",
        "creationTimestamp": created,
    }
    if owner:
        owner_kind = "Deployment" if kind == "ReplicaSet" else "ReplicaSet"
        metadata["ownerReferences"] = [{"uid": owner, "kind": owner_kind, "name": owner}]
    return {"kind": kind, "metadata": metadata}
