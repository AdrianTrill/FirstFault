import json
from typing import Any

import pytest

from firstfault.data.changes import Change, Version, find_changes
from shop import deployment

START = "2025-01-01 09:00:00"


def changes(*bodies: dict[str, Any]) -> list[Change]:
    versions = [
        Version(seen_at=f"2025-01-01 10:{10 * index:02}:00", body=body)
        for index, body in enumerate(bodies)
    ]
    return find_changes(versions, START)


def flags(variant: str) -> dict[str, Any]:
    text = json.dumps({"flags": {"slowCheckout": {"variant": variant, "state": "ENABLED"}}})
    return {"kind": "ConfigMap", "metadata": {"name": "flags"}, "data": {"flags.json": text}}


def test_an_edit_names_the_exact_field_and_time() -> None:
    before = deployment("payment", {"MODE": "live", "BANK_ADDR": "http://bank:8080"})
    # A new first variable must not make the others look changed.
    after = deployment(
        "payment", {"NEW": "1", "MODE": "live", "BANK_ADDR": "http://bank:1"}, edited="10:05:07"
    )

    found = {(c.field, c.old_value, c.new_value) for c in changes(before, after)}

    path = "spec.template.spec.containers[payment].env"
    assert found == {
        (f"{path}[BANK_ADDR].value", "http://bank:8080", "http://bank:1"),
        (f"{path}[NEW]", "(not set)", '{"name": "NEW", "value": "1"}'),
    }
    assert {c.time for c in changes(before, after)} == {"2025-01-01 10:05:07"}


def test_flags_inside_a_config_map_are_compared_one_by_one() -> None:
    [change] = changes(flags("off"), flags("on"))

    assert change.field == "data.flags.json.flags.slowCheckout.variant"
    assert (change.old_value, change.new_value) == ("off", "on")
    # Without a recorded edit time, the change is dated by when it was first seen.
    assert change.time == "2025-01-01 10:10:00"


@pytest.mark.parametrize("created", ["2025-01-01T08:00:00Z", "2025-01-01T09:30:00Z"])
def test_only_objects_created_during_the_recording_count_as_created(created: str) -> None:
    quota = {
        "kind": "ResourceQuota",
        "metadata": {"name": "memory", "namespace": "shop", "creationTimestamp": created},
        "spec": {"hard": {"memory": "1Gi"}},
    }

    found = [(c.action, c.time, c.new_value) for c in changes(quota)]

    settings = '{"spec": {"hard": {"memory": "1Gi"}}}'
    expected = [("created", "2025-01-01 09:30:00", settings)] if "T09" in created else []
    assert found == expected


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param({"status": {"replicas": 1}}, {"status": {"replicas": 0}}, id="status"),
        pytest.param(
            {"metadata": {"name": "a", "annotations": {}}},
            {
                "metadata": {
                    "name": "a",
                    "annotations": {"deployment.kubernetes.io/revision": "2"},
                }
            },
            id="revision counter",
        ),
        pytest.param(
            {"kind": "Endpoints", "subsets": [1]}, {"kind": "Endpoints", "subsets": []}, id="kind"
        ),
        pytest.param(
            {"metadata": {"ownerReferences": [{"kind": "ReplicaSet"}]}, "spec": {"a": 1}},
            {"metadata": {"ownerReferences": [{"kind": "ReplicaSet"}]}, "spec": {"a": 2}},
            id="owned by something else",
        ),
    ],
)
def test_effects_of_other_changes_are_left_out(
    before: dict[str, Any], after: dict[str, Any]
) -> None:
    assert changes(before, after) == []
