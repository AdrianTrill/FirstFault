"""Builds the dependency graph from traces, Kubernetes objects and events, without a model.

Edges point from an entity to what it depends on, so a root cause is found by following them.
"""

import json
import re
from collections.abc import Iterator
from typing import Any

import duckdb
import networkx as nx

from firstfault.data.changes import LAST_SEEN

WORKLOADS = ("Deployment", "StatefulSet", "DaemonSet")
# Policies that affect every workload in their namespace.
NAMESPACE_POLICIES = ("ResourceQuota", "LimitRange", "NetworkPolicy")
RANDOM_SUFFIX = re.compile(r"-[a-z0-9]{5}$")

CALLS = """
    SELECT caller.service, callee.service, count(*), avg((callee.status = 'Error')::INT)
    FROM spans callee JOIN spans caller
        ON callee.parent_span_id = caller.span_id AND callee.trace_id = caller.trace_id
    WHERE caller.service <> callee.service GROUP BY ALL
"""
LATEST_OBJECTS = f"""
    SELECT * FROM (
        SELECT kind, namespace, name, arg_max(body, seen_at) AS body FROM objects
        GROUP BY kind, namespace, name)
    WHERE json_extract(body, '$.{LAST_SEEN}') IS NULL
"""
# Kinds without a recorded object are custom resources, such as chaos experiments.
CUSTOM_EVENTS = """
    SELECT DISTINCT namespace, kind, name, message FROM events
    WHERE kind NOT IN (SELECT DISTINCT kind FROM objects)
"""

type Graph = nx.DiGraph[str]


def build_graph(connection: duckdb.DuckDBPyConnection) -> Graph:
    graph: Graph = nx.DiGraph()
    objects = {
        (kind, namespace, name): json.loads(body)
        for kind, namespace, name, body in connection.execute(LATEST_OBJECTS).fetchall()
    }
    workloads = {key: body for key, body in objects.items() if key[0] in WORKLOADS}
    behind = dict(_workloads_behind_services(objects, workloads))
    for (kind, namespace, name), body in workloads.items():
        node = _id(namespace, kind, name)
        for target, why in _references(namespace, body, behind):
            graph.add_edge(node, target, why=why)
        for policy, scope, policy_name in objects:
            if policy in NAMESPACE_POLICIES and scope == namespace:
                graph.add_edge(node, _id(scope, policy, policy_name), why="is limited by it")
    for (namespace, service), workload in behind.items():
        graph.add_edge(_id(namespace, "Service", service), workload, why="sends traffic to it")
    for (kind, namespace, _), body in objects.items():
        owner = owner_of(namespace, body, objects) if kind == "Pod" else None
        if owner and (host := body.get("spec", {}).get("nodeName")):
            graph.add_edge(owner, _id("", "Node", host), why="runs on it")
    for source, target, why in _permissions_and_storage(objects):
        graph.add_edge(source, target, why=why)
    _add_calls(graph, connection, workloads)
    _add_custom_resources(graph, connection, workloads)
    return graph


def _id(namespace: str, kind: str, name: str) -> str:
    return f"{namespace or 'cluster'}/{kind}/{name}"


def _workloads_behind_services(
    objects: dict[tuple[str, str, str], Any], workloads: dict[tuple[str, str, str], Any]
) -> Iterator[tuple[tuple[str, str], str]]:
    for (kind, namespace, name), body in objects.items():
        selector = body.get("spec", {}).get("selector")
        if kind != "Service" or not selector:
            continue
        for (workload_kind, scope, workload), spec in workloads.items():
            labels = spec["spec"]["template"]["metadata"].get("labels") or {}
            if scope == namespace and selector.items() <= labels.items():
                yield (namespace, name), _id(scope, workload_kind, workload)


def _references(
    namespace: str, body: Any, behind: dict[tuple[str, str], str]
) -> Iterator[tuple[str, str]]:
    """Find the config, storage and services that a workload's pod template points to."""
    pod = body["spec"]["template"]["spec"]
    if account := pod.get("serviceAccountName"):
        yield _id(namespace, "ServiceAccount", account), "runs as it"
    for volume in pod.get("volumes") or []:
        if source := volume.get("configMap"):
            yield _id(namespace, "ConfigMap", source.get("name", "")), "mounts it"
        if source := volume.get("secret"):
            yield _id(namespace, "Secret", source.get("secretName", "")), "mounts it"
        if source := volume.get("persistentVolumeClaim"):
            yield _id(namespace, "PersistentVolumeClaim", source["claimName"]), "stores data in it"
    for container in [*(pod.get("initContainers") or []), *pod["containers"]]:
        for source in container.get("envFrom") or []:
            if reference := source.get("configMapRef"):
                yield _id(namespace, "ConfigMap", reference["name"]), "reads its settings"
        for variable in container.get("env") or []:
            value = str(variable.get("value") or "")
            source = (variable.get("valueFrom") or {}).get("configMapKeyRef")
            if source:
                yield _id(namespace, "ConfigMap", source["name"]), f"reads {variable['name']}"
            for (scope, service), workload in behind.items():
                if scope == namespace and re.fullmatch(
                    rf"(\w+://)?{re.escape(service)}(:.*)?", value
                ):
                    yield workload, f"is configured with {variable['name']}={value}"


def _permissions_and_storage(
    objects: dict[tuple[str, str, str], Any],
) -> Iterator[tuple[str, str, str]]:
    """Link service accounts to their roles, and claims to the class that provides the storage."""
    for (kind, namespace, name), body in objects.items():
        if kind in ("RoleBinding", "ClusterRoleBinding"):
            role = body["roleRef"]
            # OpenShift leaves the kind out.
            role_kind = role.get("kind") or "ClusterRole"
            scope = namespace if role_kind == "Role" else ""
            for subject in body.get("subjects") or []:
                if subject["kind"] == "ServiceAccount":
                    account = _id(
                        subject.get("namespace", namespace), "ServiceAccount", subject["name"]
                    )
                    why = f"has its permissions, through {kind} {name}"
                    yield account, _id(scope, role_kind, role["name"]), why
        storage = body.get("spec", {}).get("storageClassName")
        if kind == "PersistentVolumeClaim" and storage:
            yield (
                _id(namespace, kind, name),
                _id("", "StorageClass", storage),
                "asks it for storage",
            )


def owner_of(namespace: str, pod: Any, objects: dict[tuple[str, str, str], Any]) -> str | None:
    """Find the workload that a pod belongs to, looking through its replica set or job."""
    for reference in pod["metadata"].get("ownerReferences") or []:
        kind, name = reference["kind"], reference["name"]
        if kind in ("ReplicaSet", "Job"):
            between = objects.get((kind, namespace, name), {}).get("metadata", {})
            for parent in between.get("ownerReferences") or []:
                return _id(namespace, parent["kind"], parent["name"])
        if kind in WORKLOADS or (kind == "Job" and between):
            return _id(namespace, kind, name)
    return None


def _add_calls(
    graph: Graph, connection: duckdb.DuckDBPyConnection, workloads: dict[tuple[str, str, str], Any]
) -> None:
    by_name = {name: _id(namespace, kind, name) for kind, namespace, name in workloads}
    for caller, callee, calls, error_share in connection.execute(CALLS).fetchall():
        source, target = (by_name.get(name, f"service/{name}") for name in (caller, callee))
        why = f"calls it ({calls} times in the traces, {error_share:.0%} errors)"
        if graph.has_edge(source, target):
            why = f"{graph.edges[source, target]['why']}; {why}"
        graph.add_edge(source, target, why=why)


def _add_custom_resources(
    graph: Graph, connection: duckdb.DuckDBPyConnection, workloads: dict[tuple[str, str, str], Any]
) -> None:
    """Link custom resources to the workloads and resources that their events mention."""
    rows = connection.execute(CUSTOM_EVENTS).fetchall()
    ids = {name: _id(scope, kind, RANDOM_SUFFIX.sub("", name)) for scope, kind, name, _ in rows}
    for _, _, name, message in rows:
        for kind, namespace, workload in workloads:
            if re.search(rf"\b{re.escape(namespace)}/{re.escape(workload)}-[a-z0-9]", message):
                graph.add_edge(_id(namespace, kind, workload), ids[name], why="was targeted by it")
        for other in re.findall(r"[a-z0-9-]+", message):
            if other in ids and ids[other] != ids[name]:
                graph.add_edge(ids[other], ids[name], why="was created by it")
