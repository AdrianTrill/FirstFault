"""Works out earlier versions of objects, because a cluster only shows how they are now.

Deployments keep their old pod templates as replica sets, and events tell how they were scaled. For
other objects, Kubernetes remembers who last edited which fields and when, but not the old values.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from copy import deepcopy
from datetime import UTC, datetime
from itertools import zip_longest
from typing import Any, NamedTuple

from firstfault.data.changes import BEFORE_APPLY, UNKNOWN
from firstfault.live.kubectl import GROUPS, Json, group_of

REVISION = "deployment.kubernetes.io/revision"
# Argo Rollouts numbers its replica sets like Kubernetes does.
REVISIONS = (REVISION, "rollout.argoproj.io/revision")
# Whoever writes more fields than this has probably written the whole object.
FEW = 5
# Seconds in which a new replica set gets its first pods.
SETTLING = 5
# Seconds between the end of the old pods and the start of the new ones, if a rollout has a gap.
HANDOVER = 60
# What these hold isn't what someone asked for. A namespace only has the name of a finalizer there.
NO_SETTINGS = ("metadata", "status")
NO_SETTINGS_IN_NAMESPACE = (*NO_SETTINGS, "spec")
# The last one is what programs without a name of their own go by, such as Calico's.
CONTROLLERS = (
    *("kube-controller-manager", "kubelet", "kube-scheduler", "kube-apiserver"),
    *("cloud-controller", "Go-http-client"),
)
# Tools with which people edit, and how their browsers are recorded.
TOOLS = (
    *("kubectl", "oc", "kn", "helm", "argocd", "kustomize-controller", "flux", "rancher", "k9s"),
    *("Terraform", "HashiCorp", "pulumi", "OpenAPI-Generator", "node-fetch", "curl", "Mozilla"),
)
SCALED = re.compile(r"Scaled (?:up|down) replica set (\S+) from (\d+) to (\d+)")

type Version = tuple[str, Json]
type Path = tuple[str, ...]


class Edit(NamedTuple):
    time: str
    paths: list[Path]
    # True if the whole object was written, so that nobody knows which of its fields are new.
    whole: bool


def earlier_versions(
    first: Iterable[Version], objects: Iterable[Json], events: Sequence[Json]
) -> Iterator[Version]:
    """Give what came before the first recorded version of each object, as far as it is known."""
    replica_sets: defaultdict[str, list[Json]] = defaultdict(list)
    for body in objects:
        for owner in body["metadata"].get("ownerReferences") or []:
            if body["kind"] == "ReplicaSet":
                replica_sets[owner["uid"]].append(body)
    scalings: defaultdict[tuple[str, str], list[Json]] = defaultdict(list)
    for event in events:
        if SCALED.match(event.get("message") or ""):
            about = event.get("involvedObject") or {}
            scalings[about.get("namespace", ""), about.get("name", "")].append(event)
    for recorded_at, body in first:
        metadata = body["metadata"]
        own = replica_sets.get(metadata["uid"], [])
        steps = scalings.get((metadata.get("namespace", ""), metadata["name"]), []) if own else []
        for time, version in _versions(body, own, steps):
            if time < recorded_at:
                yield time, version


def plain_time(time: str | None) -> str:
    """Write a time in UTC without its zone, as the benchmark's files do.

    Logs carry the time zone of their node.
    """
    try:
        moment = datetime.fromisoformat(time or "")
    except ValueError:
        return ""
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


def _versions(body: Json, own: Sequence[Json], events: Sequence[Json]) -> Iterator[Version]:
    """Rebuild the object as it was after each edit, from its own replica sets and scalings.

    Values that were edited later are marked as unknown.
    """
    edits = read_edits(body)
    templates = _templates(edits, own, events)
    scalings = [*_scalings(own, events)]
    # Some events are missing if they don't lead to today's size.
    if scalings and scalings[-1][2] != body["spec"].get("replicas", 1):
        scalings = []
    created = plain_time(body["metadata"].get("creationTimestamp") or "")
    moments = {
        created,
        *(edit.time for edit in edits),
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
        active = [template for time, template in templates if time <= moment]
        for edit in edits:
            if edit.time > moment and not edit.whole:
                _forget(version, edit.paths)
            elif edit.time > moment and not active:
                version[BEFORE_APPLY] = True
        # An Argo rollout can also leave its template to a deployment.
        if active and "template" in version["spec"]:
            version["spec"]["template"] = active[-1]
        if scalings:
            sizes = [new for time, _, new in scalings if time <= moment]
            version["spec"]["replicas"] = sizes[-1] if sizes else scalings[0][1]
        yield moment, version


def read_edits(body: Json) -> list[Edit]:
    """List when someone last edited which fields. The work of controllers is left out."""
    created = plain_time(body["metadata"].get("creationTimestamp"))
    ignored = NO_SETTINGS_IN_NAMESPACE if body["kind"] == "Namespace" else NO_SETTINGS
    creator_is_known, edits = False, []
    for entry in _writers(body):
        fields, time = [*_fields(entry.get("fieldsV1") or {})], plain_time(entry.get("time"))
        paths = [path for path in fields if path[0] not in ignored]
        if created and time and _seconds_between(created, time) <= 1:
            # Controllers are often as quick, but all that they do then is to hold on to it.
            creator_is_known |= any(path[:2] != ("metadata", "finalizers") for path in fields)
        elif paths and time:
            whole = entry.get("operation") == "Apply" or len(paths) > FEW
            edits.append((Edit(time, paths, whole), _by_controller(entry, body)))
    # Whatever nobody else has edited still belongs to whoever created the object. If that one
    # wrote again, Kubernetes only keeps the last time, and not which of these fields were new.
    if edits and not creator_is_known:
        index = max(range(len(edits)), key=lambda number: len(edits[number][0].paths))
        edits[index] = (edits[index][0]._replace(whole=True), edits[index][1])
    return sorted(edit for edit, by_controller in edits if not by_controller)


def kept_by_controllers(body: Json) -> bool:
    """Whether nobody but controllers ever wrote it, as far as Kubernetes knows."""
    entries = body["metadata"].get("managedFields") or []
    return bool(entries) and all(_by_controller(entry, body) for entry in entries)


def _writers(body: Json) -> list[Json]:
    """List who wrote what, except for those who only report how it is doing."""
    entries = body["metadata"].get("managedFields") or []
    return [entry for entry in entries if entry.get("subresource") != "status"]


def _by_controller(entry: Json, body: Json) -> bool:
    manager = str(entry.get("manager", ""))
    # Extensions keep updating the objects of their own kinds.
    is_own = group_of(body) not in GROUPS and len({w.get("manager") for w in _writers(body)}) < 2
    return manager.startswith(CONTROLLERS) or (is_own and not manager.startswith(TOOLS))


def _templates(
    edits: Iterable[Edit], replica_sets: Iterable[Json], events: Sequence[Json]
) -> list[tuple[str, Json]]:
    """List a deployment's pod templates with the time each came into use.

    Going back to an earlier template reuses its replica set, so one can stand for several uses.
    """
    uses = []
    for body in replica_sets:
        metadata = body["metadata"]
        template = deepcopy(body["spec"]["template"])
        for mark in ("pod-template-hash", "rollouts-pod-template-hash"):
            template["metadata"].get("labels", {}).pop(mark, None)
        created = plain_time(metadata["creationTimestamp"])
        returns = _returns(metadata["name"], created, events)
        for index, number in enumerate(_revisions(body)):
            time = returns.pop(0) if index and returns else ""
            uses.append((number, time if index else created, index > 0, template))
    # Other controllers don't number their replica sets like this.
    uses.sort(key=lambda use: use[:2])
    # If the newest revision reuses an old replica set, the last edit tells when.
    last = max((edit.time for edit in edits if any(map(_in_template, edit.paths))), default="")
    if uses and uses[-1][2] and last > uses[-1][1]:
        uses[-1] = (uses[-1][0], last, True, uses[-1][3])
    found: list[tuple[str, Json]] = []
    for _, time, _, template in uses:
        # If it isn't known when an old template returned, it replaces the one before it.
        found.append((time or found[-1][0], template))
    return found


def _revisions(replica_set: Json) -> list[int]:
    """List which revisions it has stood for, oldest first."""
    notes = replica_set["metadata"].get("annotations") or {}
    numbers = [
        number
        for mark in REVISIONS
        for number in (*notes.get(f"{mark}-history", "").split(","), notes.get(mark, ""))
    ]
    return sorted(int(number) for number in numbers if number) or [0]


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
        if len(_revisions(body)) > 1:
            reused.add(name)
    steps = []
    for event in events:
        if match := SCALED.match(event.get("message", "")):
            # Without the size of every replica set, a rollout looks like a scaling.
            if match[1] not in created:
                return
            time = event_time(event)
            order = int(event["metadata"].get("resourceVersion", 0))
            steps.append((time, order, match[1], int(match[2]), int(match[3])))
    steps.sort()
    for _, _, name, old, _ in reversed(steps):
        sizes[name] = old
    # In the middle of a rollout, the sizes don't tell how many pods were asked for.
    before = sum(sizes.values()) if sum(size > 0 for size in sizes.values()) < 2 else None
    first = True
    for (time, _, name, old, new), following in zip_longest(steps, steps[1:]):
        sizes[name] = new
        both_run = sum(size > 0 for size in sizes.values()) > 1
        # Some rollouts stop old pods first, and then start the new ones.
        makes_room = new < old and following and following[2] != name
        if both_run or (makes_room and _seconds_between(time, following[0]) <= HANDOVER):
            continue
        starts = first and (_seconds_between(created[name], time) <= SETTLING or name in reused)
        after = sum(sizes.values())
        if before is not None and after != before and not (starts and before == 0):
            yield time, before, after
        before, first = after, False


def event_time(event: Json) -> str:
    """Tell when it last happened. Some components write repeated events as a series."""
    series = event.get("series") or {}
    return plain_time(
        series.get("lastObservedTime") or event.get("lastTimestamp") or event.get("eventTime") or ""
    )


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
