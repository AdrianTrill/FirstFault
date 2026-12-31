"""What the model reads before its first question, and what it gets when it asks for details."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pytest

from cluster import EDIT, Cluster, deployment, plain, replica_sets
from firstfault.agent.describe import Reader
from firstfault.agent.graph import build_graph
from firstfault.data.load import load_incident
from firstfault.live.briefing import write_briefing
from firstfault.live.collect import Scope, collect
from firstfault.live.kubectl import Kubectl
from firstfault.sandbox.database import open_locked

LATER = f"{datetime.now(UTC) - timedelta(minutes=5):%Y-%m-%dT%H:%M:%SZ}"


def made(kind: str, name: str, at: str, **metadata: Any) -> dict[str, Any]:
    body = plain(kind, name)
    return body | {"metadata": body["metadata"] | {"creationTimestamp": at, **metadata}}


def crashing(name: str) -> dict[str, Any]:
    owner = {"uid": "web-2", "kind": "ReplicaSet", "name": "web-2"}
    state = {"name": "web", "ready": False, "state": {"waiting": {"reason": "CrashLoopBackOff"}}}
    status = {"containerStatuses": [state]}
    return made("Pod", name, EDIT, ownerReferences=[owner]) | {"status": status}


@pytest.fixture
def connection(cluster: Cluster, tmp_path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    """web crashes since its edit. Four services came at the same time, and one rule later."""
    works = deployment("cart", 1) | {"status": {"readyReplicas": 1}}
    spec = {"ports": [{"port": 80, "protocol": "TCP"}]}
    names = ("bank", "cart", "mail", "stock")
    services = [made("Service", name, EDIT) | {"spec": spec} for name in names]
    allowed = {"podSelector": {"matchLabels": {"app": "web"}}}
    rule = made("NetworkPolicy", "only-web", LATER) | {"spec": allowed}
    pods = [crashing("web-2-aaaaa"), crashing("web-2-bbbbb")]
    cluster.show([deployment("web", 2), works, *replica_sets("web"), *pods, *services, rule])
    collect(Kubectl(), Scope(minutes=60), tmp_path / "incident", tmp_path / "recording.jsonl")
    with open_locked(load_incident(tmp_path / "incident", tmp_path)) as opened:
        yield opened


def sections(connection: duckdb.DuckDBPyConnection) -> list[str]:
    return write_briefing(connection, build_graph(connection), "web is down").split("\n\n")


def test_edits_come_first_then_what_is_broken(connection: duckdb.DuckDBPyConnection) -> None:
    edited, broken, closer, happened, *_ = sections(connection)

    assert "env[CART_ADDR].value: cart:80 -> cart:81" in edited.splitlines()[1]
    assert broken.splitlines()[1:] == [
        "[objects:4] shop/Deployment/web 0 of 1 pods ready",
        "  - [objects:6] web-2-aaaaa (and 1 more pods like it): web is waiting, CrashLoopBackOff",
        "All pods of the other 1 workloads are ready.",
    ]
    assert "=== shop/Deployment/web" in closer
    assert "=== shop/Deployment/cart" not in closer
    assert "Readiness probe failed" in happened


def test_what_was_created_alone_stands_out(connection: duckdb.DuckDBPyConnection) -> None:
    [*_, happened, _, _] = sections(connection)

    [together] = [line for line in happened.splitlines() if "created together" in line]
    assert "Service/bank, Service/cart, Service/mail, Service/stock" in together
    assert "NetworkPolicy" not in together
    assert "shop/NetworkPolicy/only-web was created" in happened


def test_describe_shows_all_that_is_known(connection: duckdb.DuckDBPyConnection) -> None:
    reader = Reader(connection, build_graph(connection))

    web = reader.describe("shop/Deployment/web")

    assert reader.describe("web") == reader.describe("shop/Service/web") == web
    assert "CART_ADDR" in web
    assert "web-2-aaaaa on no node, 0 restarts: web is waiting, CrashLoopBackOff" in web
    assert "Pod/web-2-abc12 Warning Unhealthy (1 times): Readiness probe failed" in web
    assert "3 lines like: ERROR cannot reach cart:81" in web
    assert reader.describe("shop/Deployment/pay").endswith("no object of this name is recorded.")


def test_describe_shows_who_else_mentions_an_object(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    cart = Reader(connection, build_graph(connection)).describe("shop/Service/cart")

    assert "port: 80" in cart
    assert "TCP" not in cart
    assert "shop/Deployment/web" in cart.split("Also mentioned by:")[1]
