"""Gives a fresh edit the time to show its effects, before the cluster is read."""

import time
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime

from firstfault.live.collect import SYSTEM_NAMESPACES
from firstfault.live.history import kept_by_controllers, plain_time, read_edits
from firstfault.live.kubectl import Json, Kubectl

# In this time, a rollout ends, a probe fails and a pod restarts often enough to be noticed.
SECONDS = 120


def wait_for_effects(kubectl: Kubectl, say: Callable[[str], None]) -> list[Json]:
    """Return the objects as they were before the wait. They show what still changes."""
    objects = kubectl.objects()
    moment, name = max(_touched(objects), default=("", ""))
    if moment:
        now = datetime.now(UTC).replace(tzinfo=None)
        age = max((now - datetime.fromisoformat(moment)).total_seconds(), 0)
        if age < SECONDS:
            say(f"{name} was edited {age:.0f} seconds ago. Waiting until the effects show")
            time.sleep(SECONDS - age)
    return objects


def _touched(objects: Iterable[Json]) -> Iterator[tuple[str, str]]:
    """List when someone created or edited what. Whatever has an owner is made by a controller."""
    for body in objects:
        metadata = body["metadata"]
        # The cluster's own programs keep their books in config maps.
        is_book = body["kind"] == "ConfigMap" and metadata.get("namespace") in SYSTEM_NAMESPACES
        if not metadata.get("ownerReferences") and not is_book and not kept_by_controllers(body):
            name = f"{body['kind']} {metadata['name']}"
            yield plain_time(metadata.get("creationTimestamp")), name
            yield from ((edit.time, name) for edit in read_edits(body))
