"""Works out what changed in the cluster from the recorded versions of each Kubernetes object."""

import json
from collections.abc import Iterable, Iterator, Sequence
from itertools import pairwise
from typing import Any, Literal

from pydantic import BaseModel

# Controllers write these in response to other changes, so they are effects and not causes.
IGNORED_KINDS = {"Endpoints", "EndpointSlice", "IPAMBlock", "Lease", "VolumeAttachment"}
IGNORED_FIELDS = {"status", "metadata"}
IGNORED_ANNOTATIONS = {
    "deployment.kubernetes.io/revision",
    "kubectl.kubernetes.io/last-applied-configuration",
}
BOILERPLATE = IGNORED_FIELDS | {"apiVersion", "kind"}
MISSING = "(not set)"
UNKNOWN = "(not recorded)"
# Stands in the last version of an object that is gone. It holds the time when it was last seen.
LAST_SEEN = "lastSeenAt"
# Marks a version from before the whole object was applied again, if nobody knows what that changed.
BEFORE_APPLY = "beforeItWasAppliedAgain"
APPLIED_AGAIN = "applied again, but it isn't recorded what that changed"

type Json = dict[str, Any]


class Version(BaseModel, frozen=True):
    """One recorded state of an object. Times are ISO strings in UTC, which sort correctly."""

    seen_at: str
    body: Json


class Change(BaseModel, frozen=True):
    time: str
    action: Literal["created", "updated", "deleted"]
    kind: str
    namespace: str
    name: str
    field: str
    old_value: str
    new_value: str


def find_changes(versions: Sequence[Version], recording_start: str) -> list[Change]:
    """Compare the versions of one object, oldest first.

    Objects owned by another object are skipped, because their owner is what really changed.
    """
    last = versions[-1].body
    metadata = last.get("metadata", {})
    if metadata.get("ownerReferences") or last.get("kind") in IGNORED_KINDS:
        return []
    changes: list[Change] = []

    def add(
        time: str, action: Literal["created", "updated", "deleted"], field: str, old: str, new: str
    ) -> None:
        changes.append(
            Change(
                time=time,
                action=action,
                kind=last.get("kind", ""),
                namespace=metadata.get("namespace", ""),
                name=metadata.get("name", ""),
                field=field,
                old_value=old,
                new_value=new,
            )
        )

    def add_creation(body: Json) -> None:
        created = _utc(body.get("metadata", {}).get("creationTimestamp", ""))
        if created >= recording_start:
            left_out = BOILERPLATE | {BEFORE_APPLY}
            settings = {key: value for key, value in body.items() if key not in left_out}
            add(created, "created", "", MISSING, _show(settings))

    add_creation(versions[0].body)
    for before, after in pairwise(versions):
        if LAST_SEEN in after.body:
            day, _, moment = after.body[LAST_SEEN].partition(" ")
            seen = moment if after.seen_at.startswith(day) else f"{day} {moment}"
            add(after.seen_at, "deleted", "", f"last seen at {seen}", MISSING)
            continue
        if LAST_SEEN in before.body:
            add_creation(after.body)
            continue
        time = _edited_at(after.body, before.seen_at) or after.seen_at
        old_state, new_state = _desired_state(before.body), _desired_state(after.body)
        was_marked, is_marked = (each.pop(BEFORE_APPLY, False) for each in (old_state, new_state))
        if was_marked and not is_marked:
            add(time, "updated", "", UNKNOWN, APPLIED_AGAIN)
        for field, old, new in _differences(old_state, new_state):
            add(time, "updated", field, old, new)
    return changes


def _desired_state(body: Json) -> Json:
    """Keep what someone asked for, without what the cluster reports back."""
    state = {key: value for key, value in body.items() if key not in IGNORED_FIELDS}
    if body.get("kind") == "Namespace":
        # It only holds the name of a finalizer.
        state.pop("spec", None)
    metadata = body.get("metadata", {})
    annotations = metadata.get("annotations") or {}
    state["labels"] = metadata.get("labels") or {}
    state["annotations"] = {k: v for k, v in annotations.items() if k not in IGNORED_ANNOTATIONS}
    return state


def _differences(old: Any, new: Any, path: str = "") -> Iterator[tuple[str, str, str]]:
    old, new = _unpack(old), _unpack(new)
    if old == new:
        return
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(old.keys() | new.keys()):
            before, after = _same_shape(old.get(key), new.get(key))
            yield from _differences(before, after, f"{path}.{key}" if path else key)
    elif isinstance(old, list) and isinstance(new, list):
        olds, news = _by_name(old), _by_name(new)
        for key in dict.fromkeys([*olds, *news]):
            yield from _differences(olds.get(key), news.get(key), f"{path}[{key}]")
    else:
        yield path, _show(old), _show(new)


def _same_shape(old: Any, new: Any) -> tuple[Any, Any]:
    """Treat a missing block as empty, so that a new block is reported field by field."""
    if old is None and isinstance(new, dict):
        return {}, new
    if new is None and isinstance(old, dict):
        return old, {}
    return old, new


def _unpack(value: Any) -> Any:
    """Look inside JSON stored as text, which is how config maps hold feature flags."""
    if isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _by_name(items: Iterable[Any]) -> dict[str, Any]:
    """Pair list items by name, so adding one container or variable doesn't shift the others."""
    return {
        str(item.get("name", index)) if isinstance(item, dict) else str(index): item
        for index, item in enumerate(items)
    }


def _show(value: Any) -> str:
    if value is None:
        return MISSING
    return value if isinstance(value, str) else json.dumps(value, sort_keys=True)


def _edited_at(body: Json, after: str) -> str | None:
    """Read the exact edit time, which Kubernetes keeps per editor, if it falls after `after`."""
    times = [
        _utc(entry.get("time", ""))
        for entry in body.get("metadata", {}).get("managedFields") or []
        if entry.get("subresource") != "status"
    ]
    return max((time for time in times if time > after), default=None)


def _utc(time: str) -> str:
    return time.replace("T", " ").removesuffix("Z")
