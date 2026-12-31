"""Clusters hold more than an application: extensions, leftovers, and objects of any shape."""

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import pytest

from cluster import EDIT, Cluster, config_map, deployment, plain, replica_sets
from firstfault.agent.condition import LATEST, find_troubles
from firstfault.agent.describe import Reader
from firstfault.agent.evidence import problems
from firstfault.agent.graph import build_graph
from firstfault.agent.timeline import clock
from firstfault.data.load import load_incident
from firstfault.live import collect as collecting
from firstfault.live import kubectl
from firstfault.live.briefing import write_briefing
from firstfault.live.collect import Scope, collect, read_gaps
from firstfault.live.kubectl import Kubectl
from firstfault.sandbox.database import open_locked

type Json = dict[str, Any]
type Read = Callable[[], duckdb.DuckDBPyConnection]


@pytest.fixture
def read(cluster: Cluster, tmp_path: Path) -> Read:
    """Read the cluster as it is now, and return the database."""

    def collected() -> duckdb.DuckDBPyConnection:
        number = len([*tmp_path.glob("incident-*")])
        folder = tmp_path / f"incident-{number}"
        collect(Kubectl(), Scope(minutes=60), folder, tmp_path / "recording.jsonl")
        return open_locked(load_incident(folder, tmp_path / "databases"))

    return collected


def names(connection: duckdb.DuckDBPyConnection) -> list[tuple[str, str]]:
    return [(kind, name) for kind, _, name, *_ in connection.execute(LATEST).fetchall()]


def test_what_was_deleted_is_a_change_and_not_there_any_more(cluster: Cluster, read: Read) -> None:
    cluster.show([deployment("web", 2), *replica_sets("web"), config_map("on", version="1")])
    read()
    cluster.show([deployment("web", 2), *replica_sets("web")])

    connection = read()

    [row] = connection.execute("""
        SELECT kind, name, old_value FROM changes WHERE action = 'deleted'""").fetchall()
    assert row[:2] == ("ConfigMap", "flags")
    assert row[2].startswith("last seen at ")
    assert ("ConfigMap", "flags") not in names(connection)
    graph = build_graph(connection)
    described = Reader(connection, graph).describe("shop/ConfigMap/flags")
    assert described.startswith("shop/ConfigMap/flags: was deleted, last seen at ")
    assert "ConfigMap/flags was deleted" in write_briefing(connection, graph, "").split("\n")[1]


def test_an_object_can_come_back(cluster: Cluster, read: Read) -> None:
    flags = config_map("on", version="1")
    cluster.show([flags])
    read()
    cluster.show([])
    read()
    flags["metadata"] |= {"uid": "another", "creationTimestamp": EDIT}
    cluster.show([flags])

    connection = read()

    actions = "SELECT action FROM changes WHERE name = 'flags' ORDER BY row_id"
    assert {*connection.execute(actions).fetchall()} == {("created",), ("deleted",)}
    assert ("ConfigMap", "flags") in names(connection)


def test_only_extensions_are_cut_if_there_are_very_many_objects(
    cluster: Cluster, read: Read, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(collecting, "MOST_OF_A_KIND", 1)
    reports = [plain("Report", name, apiVersion="example.com/v1") for name in ("a", "b")]
    cluster.show([config_map("on", version="1"), plain("ConfigMap", "other")])
    cluster.extend({"reports.example.com": reports})
    read()
    cluster.show([plain("ConfigMap", "other")])
    cluster.extend({"reports.example.com": reports[:1]})

    deleted = read().execute("SELECT name FROM changes WHERE action = 'deleted'").fetchall()

    assert deleted == [("flags",)]


def test_what_cannot_be_listed_is_not_gone(cluster: Cluster, read: Read, tmp_path: Path) -> None:
    group = "networking.istio.io/v1"
    cluster.extend({"gateways.networking.istio.io": [plain("Gateway", "web", apiVersion=group)]})
    read()
    # Its kind gets a longer name, because another extension has one of the same name.
    other = plain("Gateway", "new", apiVersion="gateway.networking.k8s.io/v1")
    kinds = {"gateways.networking.istio.io": [plain("Gateway", "web", apiVersion=group), other]}
    cluster.extend(kinds)
    renamed = read()
    cluster.extend({"gateways.networking.istio.io": []})
    problem = "Error from server: conversion webhook for networking.istio.io/v1 failed"
    cluster.fail(problem)
    failed = read()

    for connection in (renamed, failed):
        assert not connection.execute("SELECT * FROM changes WHERE action = 'deleted'").fetchall()
    assert read_gaps(tmp_path / "incident-2").failed == [problem]


def test_what_an_older_version_recorded_openly_is_hidden_too(
    cluster: Cluster, read: Read, tmp_path: Path
) -> None:
    known = json.dumps(["2025-01-01 10:00:00.000000", config_map("on", version="1")])
    (tmp_path / "recording.jsonl").write_text(f"{known}\n")
    cluster.show([config_map("on", version="2")])

    connection = read()

    assert "planted-secret" not in str(connection.execute("SELECT body FROM objects").fetchall())
    assert not connection.execute("SELECT * FROM changes WHERE action = 'updated'").fetchall()


def test_nothing_counts_as_deleted_if_not_everything_could_be_read(
    cluster: Cluster, read: Read
) -> None:
    cluster.show([deployment("web", 2), config_map("on", version="1")])
    read()
    cluster.show([deployment("web", 2)])
    cluster.refuse("nodes")

    connection = read()

    assert not connection.execute("SELECT * FROM changes WHERE action = 'deleted'").fetchall()
    assert ("ConfigMap", "flags") not in names(connection)


ODD = [
    # It isn't stored anywhere.
    {"kind": "Package", "metadata": {"name": "odd", "creationTimestamp": None}},
    plain("Template", "odd", spec={"template": "Hello {{ .Name }}"}),
    plain("Survey", "odd", spec=None, status="sunny"),
    plain("Survey", "odd", spec=["a"], status={"conditions": "sunny"}),
    plain("RoleBinding", "odd", roleRef={"name": "view"}, subjects=None),
    {"kind": "Statistics", "metadata": {"name": "odd", "uid": "made-up"}},
]


@pytest.mark.parametrize("odd", ODD, ids=lambda body: str(body["kind"]))
def test_an_object_of_any_shape_can_be_read(odd: Json, cluster: Cluster, read: Read) -> None:
    if odd["kind"] == "RoleBinding":
        cluster.show([deployment("web", 2), odd])
    else:
        cluster.extend({"odd.example.com": [json.loads(json.dumps(odd))]})

    connection = read()

    assert "shop/Deployment/web" in write_briefing(connection, build_graph(connection), "")


def test_kinds_of_the_same_name_are_told_apart(cluster: Cluster, read: Read) -> None:
    version = "serving.knative.dev/v1"
    cluster.show([deployment("web", 2), plain("Service", "web", apiVersion="v1")])
    cluster.extend({"services.serving.knative.dev": [plain("Service", "web", apiVersion=version)]})

    connection = read()

    kind = "Service.serving.knative.dev"
    assert {("Service", "web"), (kind, "web")} <= {*names(connection)}
    [(row,)] = connection.execute("SELECT row_id FROM objects WHERE kind = ?", [kind]).fetchall()
    assert not problems(connection, f"shop/{kind}/web", [f"objects:{row}"])


def test_a_slow_extension_does_not_keep_anybody_from_the_rest(
    cluster: Cluster, tmp_path: Path, read: Read, monkeypatch: pytest.MonkeyPatch
) -> None:
    cluster.extend({"slow.example.com": []})
    script = (cluster.folder / "kubectl").read_text()
    wait = "import time\nif 'slow' in sys.argv[2]:\n    time.sleep(9)\n"
    (cluster.folder / "kubectl").write_text(script.replace("name = ", wait + "name = ", 1))
    monkeypatch.setattr(kubectl, "SECONDS", 3)

    connection = read()

    assert ("Deployment", "web") in names(connection)
    assert read_gaps(tmp_path / "incident-0").kinds == ["slow.example.com"]


def test_a_renewed_certificate_is_noticed(cluster: Cluster, read: Read) -> None:
    line = "shop tls {created} uid-1 {version} \n"
    (cluster.folder / "certificates.txt").write_text(line.format(created=EDIT, version=1))
    read()
    (cluster.folder / "certificates.txt").write_text(line.format(created=EDIT, version=2))

    [(versions,)] = read().execute("SELECT count(*) FROM objects WHERE name = 'tls'").fetchall()

    assert versions == 2


def test_only_what_a_container_wrote_is_a_log_line(cluster: Cluster, read: Read) -> None:
    lines = [
        f"{EDIT} 10%\r20%\rthe other container works\r",
        'error: container "a" in pod "b" is waiting to start',
        "unable to retrieve container logs for containerd://abc",
    ]
    (cluster.folder / "logs.txt").write_bytes("\n".join(lines).encode())

    connection = read()

    assert connection.execute("SELECT body FROM logs").fetchall() == [
        ("the other container works",)
    ]
    # It has too few lines to show only the newest ones.
    assert "container works" in Reader(connection, build_graph(connection)).describe(
        "shop/Pod/web-2-abc12"
    )


def test_the_logs_of_an_operators_pod_are_found(cluster: Cluster, read: Read) -> None:
    pod = plain("Pod", "db-1")
    pod["metadata"]["ownerReferences"] = [{"kind": "Database", "name": "db", "uid": "db"}]
    cluster.show([pod])
    connection = read()

    described = Reader(connection, build_graph(connection)).describe("shop/Pod/db-1")

    assert "cannot reach cart:81" in described


def test_logs_stay_with_the_workload_even_if_an_operator_owns_it(
    cluster: Cluster, read: Read
) -> None:
    web = deployment("web", 2)
    owner = {"kind": "Shop", "name": "main", "uid": "main"}
    web["metadata"]["ownerReferences"] = [owner]
    cluster.show([web, *replica_sets("web")])
    cluster.extend({"shops.example.com": [plain("Shop", "main")]})

    connection = read()

    assert connection.execute("SELECT DISTINCT service FROM logs").fetchall() == [("web",)]


def test_an_older_time_names_its_day() -> None:
    now = datetime(2025, 1, 2, 12)

    assert clock(datetime(2025, 1, 2, 10), now) == "10:00:00"
    assert clock(datetime(2025, 1, 1, 10), now) == "2025-01-01 10:00:00"


def test_a_pod_without_a_workload_is_described_once(cluster: Cluster, read: Read) -> None:
    state = {"name": "a", "ready": False, "state": {"waiting": {"reason": "CrashLoopBackOff"}}}
    pod = plain("Pod", "alone", status={"containerStatuses": [state]})
    cluster.show([pod])
    connection = read()

    assert [trouble.entity for trouble in find_troubles(connection)] == ["shop/Pod/alone"]
    described = Reader(connection, build_graph(connection)).describe("shop/Pod/alone")
    assert described.count("alone on no node, 0 restarts: a is waiting, CrashLoopBackOff") == 1


def test_only_a_pod_is_its_own_pod(cluster: Cluster, read: Read) -> None:
    connection = read()

    described = Reader(connection, build_graph(connection)).describe("shop/ConfigMap/flags")

    assert "Pods" not in described
