"""Works out earlier versions of objects, because a cluster only shows how they are now.

Deployments keep their old pod templates as replica sets, and events tell how they were scaled. For
other objects, Kubernetes remembers who last edited which fields and when, but not the old values.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from itertools import zip_longest
from typing import Any

from firstfault.live.kubectl import Json

REVISION = "deployment.kubernetes.io/revision"
REVISION_HISTORY = "deployment.kubernetes.io/revision-history"
LAST_APPLIED = "kubectl.kubernetes.io/last-applied-configuration"
UNKNOWN = "(not recorded)"
# More fields than this mean that the whole object was applied again, so any of them may be new.
FEW = 5
# Seconds in which a new replica set gets its first pods.
SETTLING = 5
# Seconds between the end of the old pods and the start of the new ones, if a rollout has a gap.
HANDOVER = 60
# The last one is what programs without a name of their own go by, such as Calico's.
CONTROLLERS = (
    *("kube-controller-manager", "kubelet", "kube-scheduler", "kube-apiserver"),
    *("cloud-controller", "Go-http-client"),
)
SCALED = re.compile(r"Scaled (?:up|down) replica set (\S+) from (\d+) to (\d+)")
CONFIDENTIAL = ("password", "passwd", "secret", "token", "apikey", "api_key", "credential")

type Version = tuple[str, Json]
type Path = tuple[str, ...]


def earlier_versions(
    first: Iterable[Version], objects: Iterable[Json], events: Sequence[Json]
) -> Iterator[Version]:
    """Give what came before the first recorded version of each object, as far as it is known."""
    replica_sets = [body for body in objects if body["kind"] == "ReplicaSet"]
    for recorded_at, body in first:
        for time, version in _versions(body, replica_sets, events):
            if time < recorded_at:
                yield time, version


def plain_time(time: str) -> str:
    """Write a time in UTC without its zone, as the benchmark's files do.

    Logs carry the time zone of their node.
    """
    try:
        moment = datetime.fromisoformat(time)
    except ValueError:
        return ""
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


def _versions(
    body: Json, replica_sets: Sequence[Json], events: Sequence[Json]
) -> Iterator[Version]:
    """Rebuild the object as it was after each edit. Values edited later are marked as unknown."""
    edits = read_edits(body)
    uid = body["metadata"].get("uid")
    own = [
        replica_set
        for replica_set in replica_sets
        if uid in [owner["uid"] for owner in replica_set["metadata"].get("ownerReferences") or []]
    ]
    templates = _templates(edits, own, events)
    scalings = [*_scalings(own, events)]
    # Some events are missing if they don't lead to today's size.
    if scalings and scalings[-1][2] != body["spec"].get("replicas", 1):
        scalings = []
    created = plain_time(body["metadata"].get("creationTimestamp", ""))
    moments = {
        created,
        *(time for time, _ in edits),
        *(time for time, _ in templates),
        *(time for time, *_ in scalings),
    }
    if len(moments) == 1:
        return
    for moment in sorted(moments):
        version = deepcopy(body)
        version["metadata"].pop("managedFields", None)
        # Without this, going back to earlier values would look like one and the same version.
        version["metadata"]["resourceVersion"] = f"rebuilt for {moment}"
        for time, paths in edits:
            if time > moment and len(paths) <= FEW:
                _forget(version, paths)
        if active := [template for time, template in templates if time <= moment]:
            version["spec"]["template"] = active[-1]
        if scalings:
            sizes = [new for time, _, new in scalings if time <= moment]
            version["spec"]["replicas"] = sizes[-1] if sizes else scalings[0][1]
        yield moment, version


def read_edits(body: Json) -> list[tuple[str, list[Path]]]:
    """List when someone last edited which fields. The work of controllers is left out."""
    metadata = body["metadata"]
    created = metadata.get("creationTimestamp", "")
    found = []
    for entry in metadata.get("managedFields") or []:
        if (
            _by_controller(entry)
            or entry.get("subresource") == "status"
            or entry.get("time", "") <= created
        ):
            continue
        paths = [path for path in _fields(entry.get("fieldsV1") or {}) if path[0] != "metadata"]
        if paths:
            found.append((plain_time(entry["time"]), paths))
    return sorted(found)


def kept_by_controllers(body: Json) -> bool:
    """Whether nobody but controllers ever wrote it, as far as Kubernetes knows."""
    entries = body["metadata"].get("managedFields") or []
    return bool(entries) and all(map(_by_controller, entries))


def _by_controller(entry: Json) -> bool:
    return str(entry.get("manager", "")).startswith(CONTROLLERS)


def _templates(
    edits: list[tuple[str, list[Path]]], replica_sets: Iterable[Json], events: Sequence[Json]
) -> list[tuple[str, Json]]:
    """List a deployment's pod templates with the time each came into use.

    Going back to an earlier template reuses its replica set, so one can stand for several uses.
    """
    uses = []
    for body in replica_sets:
        metadata = body["metadata"]
        notes = metadata.get("annotations") or {}
        numbers = [*notes.get(REVISION_HISTORY, "").split(","), notes.get(REVISION, "0")]
        template = deepcopy(body["spec"]["template"])
        template["metadata"].get("labels", {}).pop("pod-template-hash", None)
        created = plain_time(metadata["creationTimestamp"])
        returns = _returns(metadata["name"], created, events)
        for index, number in enumerate(sorted(int(number) for number in numbers if number)):
            time = returns.pop(0) if index and returns else ""
            uses.append((number, time if index else created, template))
    uses.sort(key=lambda use: use[0])
    # The last edit made the newest revision, even if its replica set is older.
    last = max((time for time, paths in edits if any(map(_in_template, paths))), default="")
    if uses and last > uses[-1][1]:
        uses[-1] = (uses[-1][0], last, uses[-1][2])
    found: list[tuple[str, Json]] = []
    for _, time, template in uses:
        # If it isn't known when an old template returned, it replaces the one before it.
        found.append((time or found[-1][0], template))
    return found


def _returns(replica_set: str, created: str, events: Iterable[Json]) -> list[str]:
    """Find when an old replica set got pods again."""
    times = []
    for event in events:
        match = SCALED.match(event.get("message", ""))
        if match and match[1] == replica_set and match[2] == "0":
            time = event_time(event)
            if _seconds_between(created, time) > SETTLING:
                times.append(time)
    return sorted(times)


def _scalings(
    replica_sets: Iterable[Json], events: Iterable[Json]
) -> Iterator[tuple[str, int, int]]:
    """List when a deployment was given another size, with the old and the new one.

    A rollout also changes the sizes of replica sets, step by step. Only what it leads to counts.
    """
    created, sizes, reused = {}, {}, set()
    for body in replica_sets:
        name = body["metadata"]["name"]
        created[name] = plain_time(body["metadata"]["creationTimestamp"])
        sizes[name] = body["spec"].get("replicas", 0)
        if REVISION_HISTORY in (body["metadata"].get("annotations") or {}):
            reused.add(name)
    steps = []
    for event in events:
        match = SCALED.match(event.get("message", ""))
        if match and match[1] in created:
            time = event_time(event)
            order = int(event["metadata"].get("resourceVersion", 0))
            steps.append((time, order, match[1], int(match[2]), int(match[3])))
    steps.sort()
    for _, _, name, old, _ in reversed(steps):
        sizes[name] = old
    before, first = sum(sizes.values()), True
    for (time, _, name, old, new), following in zip_longest(steps, steps[1:]):
        sizes[name] = new
        both_run = sum(size > 0 for size in sizes.values()) > 1
        # Some rollouts stop old pods first, and then start the new ones.
        makes_room = new < old and following and following[2] != name
        if both_run or (makes_room and _seconds_between(time, following[0]) <= HANDOVER):
            continue
        starts = first and (_seconds_between(created[name], time) <= SETTLING or name in reused)
        after = sum(sizes.values())
        if after != before and not (starts and before == 0):
            yield time, before, after
        before, first = after, False


def event_time(event: Json) -> str:
    return plain_time(event.get("lastTimestamp") or event.get("eventTime") or "")


def _seconds_between(earlier: str, later: str) -> float:
    return (datetime.fromisoformat(later) - datetime.fromisoformat(earlier)).total_seconds()


def _in_template(path: Path) -> bool:
    return path[:2] == ("spec", "template")


def _forget(body: Json, paths: Iterable[Path]) -> None:
    for *parents, leaf in paths:
        block: Any = body
        for key in parents:
            block = block.get(key) if isinstance(block, dict) else None
        if isinstance(block, dict) and leaf in block:
            block[leaf] = UNKNOWN


def _fields(owned: Json, path: Path = ()) -> Iterator[Path]:
    """List the paths in Kubernetes' record of owned fields, as in {"f:data": {"f:flags": {}}}."""
    for key, below in owned.items():
        if key.startswith("f:"):
            here = (*path, key.removeprefix("f:"))
            yield from [*_fields(below or {}, here)] or [here]


def hide_confidential(body: Json) -> Json:
    """Replace values whose names sound confidential, but keep it visible when they change."""
    body = deepcopy(body)
    # It repeats the whole object, including its confidential values.
    (body["metadata"].get("annotations") or {}).pop(LAST_APPLIED, None)
    if body["kind"] == "ConfigMap":
        data = body.get("data") or {}
        body["data"] = {key: _hidden(key, value) for key, value in data.items()}
    spec = body.get("spec") or {}
    pod = (spec.get("template") or {}).get("spec") or spec
    for container in [*(pod.get("initContainers") or []), *(pod.get("containers") or [])]:
        for variable in container.get("env") or []:
            if "value" in variable:
                variable["value"] = _hidden(variable["name"], variable["value"])
    return body


def _hidden(name: str, value: str) -> str:
    if value == UNKNOWN or not any(word in name.lower() for word in CONFIDENTIAL):
        return value
    return f"(hidden, version {sha256(value.encode()).hexdigest()[:4]})"
