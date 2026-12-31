"""Reads a real cluster. Runs only if TEST_CLUSTER names the context of one that may be changed."""

import os
import subprocess
from collections.abc import Iterator

import duckdb
import networkx as nx
import pytest

from firstfault.agent.graph import build_graph
from firstfault.agent.timeline import build_timeline
from firstfault.data.load import load_incident
from firstfault.live.collect import Gaps, Scope, collect, read_gaps
from firstfault.live.kubectl import Kubectl
from firstfault.sandbox.database import open_locked

CONTEXT = os.environ.get("TEST_CLUSTER", "")
pytestmark = pytest.mark.skipif(not CONTEXT, reason="needs a throwaway cluster")

LINES = 9000
# A shop whose log hides one error, whose account may look at pods, and whose storage can't exist.
SHOP = f"""
apiVersion: v1
kind: Namespace
metadata: {{name: bookshop}}
---
apiVersion: v1
kind: ServiceAccount
metadata: {{name: reader, namespace: bookshop}}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {{name: look, namespace: bookshop}}
rules: [{{apiGroups: [""], resources: [pods], verbs: [get]}}]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {{name: reader-can-look, namespace: bookshop}}
roleRef: {{apiGroup: rbac.authorization.k8s.io, kind: Role, name: look}}
subjects: [{{kind: ServiceAccount, name: reader, namespace: bookshop}}]
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {{name: covers, namespace: bookshop}}
spec:
  storageClassName: made-up
  accessModes: [ReadWriteOnce]
  resources: {{requests: {{storage: 1Gi}}}}
---
apiVersion: apps/v1
kind: Deployment
metadata: {{name: shelf, namespace: bookshop}}
spec:
  selector: {{matchLabels: {{app: shelf}}}}
  template:
    metadata: {{labels: {{app: shelf}}}}
    spec:
      serviceAccountName: reader
      containers:
      - name: shelf
        image: busybox:1.36
        command: [sh, -c]
        args:
        - |
          for i in $(seq {LINES}); do
            [ $i = 100 ] && echo "ERROR no free connection"
            echo "INFO book $i is there"
          done
          sleep 3600
"""


def _kubectl(*arguments: str, given: str = "") -> None:
    command = ["kubectl", f"--context={CONTEXT}", *arguments]
    subprocess.run(command, input=given, encoding="utf-8", check=True)


@pytest.fixture(scope="module")
def connection(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[duckdb.DuckDBPyConnection]:
    folder = tmp_path_factory.mktemp("cluster")
    _kubectl("apply", "--filename=-", given=SHOP)
    _kubectl("rollout", "status", "deployment/shelf", "--namespace=bookshop", "--timeout=180s")
    collect(Kubectl(CONTEXT), Scope(60), folder / "incident", folder / "recording.jsonl")
    assert read_gaps(folder / "incident") == Gaps()
    with open_locked(load_incident(folder / "incident", folder)) as opened:
        yield opened
    _kubectl("delete", "namespace", "bookshop", "--wait=false")


def test_every_kind_is_read_but_not_the_built_in_roles(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    found = connection.execute("SELECT DISTINCT kind, name FROM objects").fetchall()

    kinds = {kind for kind, _ in found}
    assert {"Deployment", "Pod", "Node", "PersistentVolumeClaim", "StorageClass"} <= kinds
    assert {"ServiceAccount", "Role", "RoleBinding", "ClusterRole"} <= kinds
    assert ("ClusterRole", "view") not in found
    assert "Secret" not in kinds


def test_an_old_error_in_a_long_log_is_pointed_out(connection: duckdb.DuckDBPyConnection) -> None:
    timeline = build_timeline(connection, with_logs=True)

    assert f"bookshop/shelf wrote 1 of its {LINES + 1:,} lines like this: ERROR" in timeline


def test_the_graph_leads_from_a_workload_to_its_permissions_and_storage(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    graph = build_graph(connection)

    assert nx.has_path(graph, "bookshop/Deployment/shelf", "bookshop/Role/look")
    assert graph.has_edge("bookshop/PersistentVolumeClaim/covers", "cluster/StorageClass/made-up")
