"""Checks the benchmark's expected answers against its own recordings.

It reads the answers and the data, but never what an agent said or scored. So nobody can pick the
incidents that suit an agent.
"""

import json
from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import Any, Literal

import duckdb
from pydantic import BaseModel

from firstfault.data.download import DataFolder
from firstfault.data.load import load_incident
from firstfault.sandbox.database import open_locked
from firstfault.scoring.ground_truth import Entity, GroundTruth, load_ground_truth
from firstfault.scoring.second_opinion import fits

# A namespace counts as recorded if anything in it was.
RECORDED = """
    SELECT DISTINCT kind, namespace, name FROM objects
    UNION SELECT DISTINCT kind, namespace, name FROM events
    UNION SELECT DISTINCT 'Namespace', '', namespace FROM objects WHERE namespace <> ''
"""
EDITS = """
    SELECT time, field, new_value FROM changes
    WHERE action = 'updated' AND (kind, namespace, name) = ($kind, $namespace, $name)
    ORDER BY time
"""
LATEST = """
    SELECT name, arg_max(body, seen_at) FROM objects
    WHERE namespace = $namespace AND kind IN ('Deployment', 'StatefulSet', 'DaemonSet')
    GROUP BY name ORDER BY name
"""
# The metrics cover the whole recording, but the events may stop earlier.
NEW_PODS = """
    SELECT count(*) > 0 FROM (
        SELECT name, min(time) AS first_seen FROM events WHERE kind = 'Pod' GROUP BY name
        UNION ALL SELECT pod, min(time) FROM metrics GROUP BY pod
    ) WHERE first_seen > $edited AND regexp_full_match(name, $workload || '-[a-z0-9]+-[a-z0-9]{5}')
"""
RESTARTED = """
    SELECT DISTINCT name FROM changes
    WHERE field LIKE '%restartedAt' AND abs(epoch(time) - epoch($edited::TIMESTAMP)) <= 60
    ORDER BY name
"""
SAME_EDIT = """
    SELECT DISTINCT kind, namespace, name FROM changes
    WHERE action = 'updated' AND (field, new_value) = ($field, $value)
        AND abs(epoch(time) - epoch($edited::TIMESTAMP)) <= 60
"""

type Named = tuple[str, str, str]


class Flaw(BaseModel, frozen=True):
    """Why an expected answer doesn't fit the data."""

    kind: Literal["never loaded", "not recorded", "no effect", "incomplete"]
    explanation: str
    # What did break the application, if the data shows it.
    instead: tuple[str, ...] = ()


def find_flaws(incidents: Iterable[str], data: DataFolder) -> dict[str, Flaw]:
    flaws = {}
    for name in incidents:
        incident, truth = data.incident(name), load_ground_truth(data.answer(name))
        with open_locked(load_incident(incident.snapshot, incident.databases)) as connection:
            if flaw := check_answer(truth, connection):
                flaws[name] = flaw
    return flaws


def check_answer(truth: GroundTruth, connection: duckdb.DuckDBPyConnection) -> Flaw | None:
    recorded: list[Named] = connection.execute(RECORDED).fetchall()
    expected = [entity for entity in truth.groups if entity.root_cause]
    causes = [named for named in recorded if any(_is(named, entity) for entity in expected)]
    # Some answers use an outdated name. The cause may still be there, so give them the benefit.
    kinds = {entity.kind.lower() for entity in expected}
    causes = causes or [named for named in recorded if named[0].lower() in kinds]
    return next(
        (
            flaw
            for check in (_not_recorded, _never_loaded, _no_effect, _incomplete)
            for flaw in check(connection, expected, sorted(causes))
        ),
        None,
    )


def _is(named: Named, entity: Entity) -> bool:
    kind, namespace, name = named
    return fits(f"{namespace or 'cluster'}/{kind}/{name}", entity)


def _edits(connection: duckdb.DuckDBPyConnection, named: Named) -> list[tuple[datetime, str, str]]:
    kind, namespace, name = named
    given = {"kind": kind, "namespace": namespace, "name": name}
    return connection.execute(EDITS, given).fetchall()


def _not_recorded(
    connection: duckdb.DuckDBPyConnection, expected: list[Entity], causes: list[Named]
) -> Iterator[Flaw]:
    if not causes:
        yield Flaw(kind="not recorded", explanation=f"no {expected[0].kind} was recorded")
    # A config map does nothing by itself, so an edit must have made it the cause.
    elif all(named[0] == "ConfigMap" and not _edits(connection, named) for named in causes):
        yield Flaw(kind="not recorded", explanation=f"no edit of {causes[0][2]} was recorded")


def _never_loaded(
    connection: duckdb.DuckDBPyConnection, _: list[Entity], causes: list[Named]
) -> Iterator[Flaw]:
    """A config map that a workload only copies when it starts, edited while that was running."""
    for kind, namespace, name in causes:
        edits = _edits(connection, (kind, namespace, name)) if kind == "ConfigMap" else []
        for edited, _field, _value in edits[:1]:
            for workload, body in connection.execute(LATEST, {"namespace": namespace}).fetchall():
                given = {"workload": workload, "edited": edited}
                [(has_new_pod,)] = connection.execute(NEW_PODS, given).fetchall()
                if _only_copies(json.loads(body), name) and not has_new_pod:
                    rows = connection.execute(RESTARTED, {"edited": edited}).fetchall()
                    yield Flaw(
                        kind="never loaded",
                        explanation=f"{workload} copies {name} only when it starts, and it didn't "
                        f"restart after the edit at {edited:%H:%M:%S}",
                        instead=tuple(restarted for (restarted,) in rows),
                    )


def _only_copies(workload: Any, config_map: str) -> bool:
    """True if only init containers can read the config map."""
    pod = workload["spec"]["template"]["spec"]
    volumes = {
        volume["name"]
        for volume in pod.get("volumes") or []
        if (volume.get("configMap") or {}).get("name") == config_map
    }
    initial, running = (
        {
            mount["name"]
            for container in pod.get(key) or []
            for mount in container.get("volumeMounts") or []
        }
        for key in ("initContainers", "containers")
    )
    return bool(volumes & initial) and not volumes & running


def _no_effect(
    connection: duckdb.DuckDBPyConnection, _: list[Entity], causes: list[Named]
) -> Iterator[Flaw]:
    for kind, namespace, name in causes:
        if kind == "NetworkPolicy":
            given = {"namespace": namespace, "name": name}
            [(body,)] = connection.execute(
                "SELECT arg_max(body, seen_at) FROM objects WHERE kind = 'NetworkPolicy' "
                "AND (namespace, name) = ($namespace, $name)",
                given,
            ).fetchall()
            # In Kubernetes, an empty rule matches all traffic.
            if {} in (json.loads(body)["spec"].get("ingress") or []):
                yield Flaw(kind="no effect", explanation=f"{name} allows all traffic")


def _incomplete(
    connection: duckdb.DuckDBPyConnection, expected: list[Entity], causes: list[Named]
) -> Iterator[Flaw]:
    """The same edit was made to something that the answer leaves out."""
    for cause in causes:
        for edited, field, value in _edits(connection, cause):
            given = {"field": field, "value": value, "edited": edited}
            for other in sorted(connection.execute(SAME_EDIT, given).fetchall()):
                if not any(_is(other, entity) for entity in expected):
                    explanation = f"{other[2]} got the same edit as {cause[2]}, {field}={value}"
                    yield Flaw(kind="incomplete", explanation=explanation)
