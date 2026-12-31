"""Working out how objects were before, from what Kubernetes still knows about them."""

from itertools import groupby
from typing import Any

import pytest

from cluster import deployment, plain, replica_sets
from firstfault.data.changes import APPLIED_AGAIN, BEFORE_APPLY, Version, find_changes
from firstfault.live.history import (
    FEW,
    REVISION,
    REVISIONS,
    earlier_versions,
    event_time,
    read_edits,
)

ADDRESS = "spec.template.spec.containers.0.env.0.value"


def _at(minutes: int) -> str:
    return f"2025-01-01T10:{minutes:02}:00Z"


def _scaled(replica_set: str, old: int, new: int, minutes: int) -> dict[str, object]:
    direction = "up" if new > old else "down"
    message = f"Scaled {direction} replica set {replica_set} from {old} to {new}"
    return {
        "message": message,
        "lastTimestamp": _at(minutes),
        "metadata": {"resourceVersion": str(minutes)},
        "involvedObject": {"kind": "Deployment", "namespace": "shop", "name": "web"},
    }


def _history(
    body: dict[str, object],
    *events: dict[str, object],
    path: str,
    revisions: dict[str, tuple[str, str]] | None = None,
    mark: str = REVISION,
) -> list[tuple[str, object]]:
    """The versions before now, reduced to one value."""
    old, new = replica_sets("web")
    for replica_set in (old, new):
        if revisions:
            earlier, current = revisions[replica_set["metadata"]["name"]]
            notes = {f"{mark}-history": earlier, mark: current}
            replica_set["metadata"]["annotations"] = notes
    old["metadata"]["creationTimestamp"], new["metadata"]["creationTimestamp"] = _at(0), _at(10)
    versions = earlier_versions([("2026", body)], [old, new], events)
    found = []
    for time, version in versions:
        value: object = version
        for key in path.split("."):
            value = value[int(key)] if isinstance(value, list) else value[key]  # type: ignore[index]
        found.append((time[14:16], value))
    return found


def _written_again(body: dict[str, Any], *, by: str, settings: int = FEW + 1) -> dict[str, Any]:
    """The object with some settings that were all written at once, long after it was created."""
    names = [f"setting-{number}" for number in range(settings)]
    entry = {
        "manager": by,
        "time": _at(20),
        "fieldsV1": {"f:data": {f"f:{name}": {} for name in names}},
    }
    metadata = {**body["metadata"], "creationTimestamp": _at(0), "managedFields": [entry]}
    return {**body, "data": dict.fromkeys(names, "on"), "metadata": metadata}


def test_scaling_is_told_apart_from_a_slow_rollout() -> None:
    body = deployment("web", 2)
    body["metadata"]["creationTimestamp"] = _at(0)
    body["spec"]["replicas"] = 0
    events = [
        _scaled("web-1", 0, 2, 0),
        _scaled("web-2", 0, 1, 10),
        _scaled("web-1", 2, 1, 12),
        _scaled("web-2", 1, 2, 13),
        _scaled("web-1", 1, 0, 15),
        _scaled("web-2", 2, 0, 20),
    ]

    sizes = _history(body, *events, path="spec.replicas")

    assert sizes == [("00", 2), ("10", 2), ("20", 0)]


@pytest.mark.parametrize(
    ("steps", "sizes"),
    [
        # It was edited right after it was created.
        ([("web-1", 0, 1, 0), ("web-2", 0, 1, 1), ("web-1", 1, 0, 2)], [1]),
        # The old pod makes room for the new one.
        ([("web-1", 1, 0, 9), ("web-2", 0, 1, 10)], [1]),
        # Two old pods do so one after the other.
        ([("web-1", 2, 1, 9), ("web-2", 0, 1, 10), ("web-1", 1, 0, 11), ("web-2", 1, 2, 12)], [2]),
        # It was stopped, edited, and only started again after a while.
        ([("web-1", 1, 0, 5), ("web-2", 0, 1, 10)], [1, 0, 1]),
        # Another size came with the edit.
        ([("web-2", 0, 3, 10), ("web-1", 1, 0, 11)], [1, 3]),
        # The first events are missing.
        ([("web-2", 2, 1, 11)], [4]),
    ],
)
def test_only_what_a_rollout_leads_to_is_scaling(
    steps: list[tuple[str, int, int, int]], sizes: list[int]
) -> None:
    body = deployment("web", 2)
    body["metadata"]["creationTimestamp"] = _at(0)
    body["spec"]["replicas"] = sizes[-1]

    found = _history(body, *(_scaled(*step) for step in steps), path="spec.replicas")

    assert [size for size, _ in groupby(size for _, size in found)] == sizes


def test_a_rollout_is_no_scaling_if_its_old_replica_set_is_gone() -> None:
    body = deployment("web", 2)
    body["metadata"]["creationTimestamp"] = _at(0)
    body["spec"]["replicas"] = 2
    steps = [_scaled("web-0", 2, 1, 11), _scaled("web-2", 0, 1, 10), _scaled("web-2", 1, 2, 12)]

    assert {size for _, size in _history(body, *steps, path="spec.replicas")} == {2}


def test_a_later_edit_does_not_change_when_the_template_was_edited() -> None:
    body = deployment("web", 2)
    fields: dict[str, object] = {"f:spec": {"f:replicas": {}, "f:template": {"f:spec": {}}}}
    entry = {"manager": "helm", "time": _at(40), "fieldsV1": fields}
    body["metadata"] |= {"creationTimestamp": _at(0), "managedFields": [entry]}

    values = _history(body, path=ADDRESS)

    assert values == [("00", "cart:80"), ("10", "cart:81"), ("40", "cart:81")]


@pytest.mark.parametrize("mark", REVISIONS)
def test_a_rollback_is_dated_by_its_own_edit(mark: str) -> None:
    body = deployment("web", 1)
    body["metadata"]["creationTimestamp"] = _at(0)
    fields: dict[str, object] = {"f:spec": {"f:template": {"f:spec": {"f:containers": {}}}}}
    entry = {"manager": "kubectl-rollout", "time": _at(20), "fieldsV1": fields}
    body["metadata"]["managedFields"] = [entry]

    revisions = {"web-1": ("1", "3"), "web-2": ("", "2")}
    values = _history(body, path=ADDRESS, revisions=revisions, mark=mark)

    assert values == [("00", "cart:80"), ("10", "cart:81"), ("20", "cart:80")]


def test_making_the_same_edit_again_is_seen_although_its_replica_set_is_reused() -> None:
    body = deployment("web", 2)
    body["metadata"]["creationTimestamp"] = _at(0)
    fields: dict[str, object] = {"f:spec": {"f:template": {"f:spec": {"f:containers": {}}}}}
    entry = {"manager": "kubectl-set", "time": _at(40), "fieldsV1": fields}
    body["metadata"]["managedFields"] = [entry]
    history = {"web-1": ("1", "3"), "web-2": ("2", "4")}

    unknown = _history(body, path=ADDRESS, revisions=history)
    known = _history(body, _scaled("web-1", 0, 1, 25), path=ADDRESS, revisions=history)
    marks = _history(body, path="metadata.resourceVersion", revisions=history)

    # Without an event, it isn't known when the first address returned, only that it did.
    assert unknown == [("00", "cart:80"), ("10", "cart:80"), ("40", "cart:81")]
    assert known == [("00", "cart:80"), ("10", "cart:81"), ("25", "cart:80"), ("40", "cart:81")]
    # The loader merges versions that look the same, so each needs its own mark.
    assert len({mark for _, mark in marks}) == len(marks)
    sizes = _history(body, _scaled("web-1", 0, 1, 25), path="spec.replicas", revisions=history)
    assert {size for _, size in sizes} == {1}


def test_only_its_own_events_tell_how_a_deployment_was_scaled() -> None:
    body = deployment("web", 2)
    body["metadata"]["creationTimestamp"] = _at(0)
    # The same template gives a replica set the same name in every namespace.
    elsewhere = _scaled("web-2", 1, 0, 20)
    elsewhere["involvedObject"] = {"kind": "Deployment", "namespace": "staging", "name": "web"}

    sizes = _history(body, elsewhere, path="spec.replicas")

    assert {size for _, size in sizes} == {1}


@pytest.mark.parametrize("settings", [1, FEW + 1])
def test_a_config_map_that_was_applied_again_is_an_edit_without_details(settings: int) -> None:
    flags = plain("ConfigMap", "flags")
    body = _written_again(flags, by="kubectl-client-side-apply", settings=settings)

    [before, after] = earlier_versions([("2026", body)], [], [])
    versions = [Version(seen_at=time, body=each) for time, each in (before, after, ("2026", body))]
    [change] = find_changes(versions, recording_start="2026")

    assert (change.time[14:16], change.field, change.new_value) == ("20", "", APPLIED_AGAIN)


def test_an_edit_by_somebody_else_has_details_however_little_the_creator_still_owns() -> None:
    body = _written_again(plain("ConfigMap", "flags"), by="kubectl-edit", settings=2)
    creator: dict[str, Any] = {"manager": "helm", "time": _at(0)}
    creator["fieldsV1"] = {"f:metadata": {"f:labels": {"f:app": {}}}}
    body["metadata"]["managedFields"].append(creator)

    [edit] = read_edits(body)

    assert not edit.whole
    # What an operator does right after the creation says nothing about who the creator was.
    creator["fieldsV1"] = {"f:metadata": {"f:finalizers": {}}}
    [edit] = read_edits(body)
    assert edit.whole


def test_an_object_that_was_recorded_before_it_was_applied_again_has_one_edit() -> None:
    flags = plain("ConfigMap", "flags", data={"checkout": "on"})
    bodies = [flags, flags | {BEFORE_APPLY: True}, flags]
    versions = [Version(seen_at=_at(5 * n), body=body) for n, body in enumerate(bodies)]

    [change] = find_changes(versions, recording_start="9999")

    assert change.new_value == APPLIED_AGAIN


def test_a_workload_without_its_old_replica_sets_was_applied_again() -> None:
    body = _written_again(deployment("web", 2), by="helm")
    [_, new] = replica_sets("web")
    new["metadata"]["creationTimestamp"] = _at(20)

    [before, *_] = earlier_versions([("2026", body)], [new], [])

    assert before[1][BEFORE_APPLY]


@pytest.mark.parametrize(("tool", "edits"), [("ndm", 0), ("helm", 1), ("Mozilla", 1)])
def test_an_extension_keeping_its_own_objects_up_to_date_is_no_edit(tool: str, edits: int) -> None:
    disk = plain("BlockDevice", "disk") | {"apiVersion": "openebs.io/v1alpha1"}

    assert len(read_edits(_written_again(disk, by=tool))) == edits


@pytest.mark.parametrize(
    "event",
    [
        {"lastTimestamp": _at(5)},
        {"eventTime": _at(5)},
        {"eventTime": _at(1), "series": {"count": 7, "lastObservedTime": _at(5)}},
    ],
)
def test_an_event_is_dated_by_when_it_happened_last(event: dict[str, object]) -> None:
    assert event_time(event)[14:16] == "05"
