"""Reads a real cluster. Runs only if TEST_CLUSTER names the context of one that may be changed."""

import os
import subprocess
import time
from collections.abc import Iterator

import duckdb
import networkx as nx
import pytest

from firstfault.agent.graph import build_graph
from firstfault.agent.timeline import build_timeline
from firstfault.data.changes import APPLIED_AGAIN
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
---
apiVersion: v1
kind: Pod
metadata: {{name: till, namespace: bookshop}}
spec:
  initContainers:
  - {{name: opens, image: "busybox:1.36", command: [echo, the till is open]}}
  containers:
  - {{name: broken, image: "registry.invalid/none:1"}}
  - {{name: works, image: "busybox:1.36", command: [sh, -c, "echo the till works; sleep 3600"]}}
"""
PRICES = """
apiVersion: v1
kind: ConfigMap
metadata: {name: prices, namespace: bookshop}
data: {a: "1", b: "1", c: "1", d: "1", e: "1", f: "1"}
"""
WORKS = "jsonpath={.status.containerStatuses[?(@.name=='works')].ready}=true"


def _kubectl(*arguments: str, given: str = "") -> None:
    command = ["kubectl", f"--context={CONTEXT}", *arguments]
    subprocess.run(command, input=given, encoding="utf-8", check=True)


@pytest.fixture(scope="module")
def connection(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[duckdb.DuckDBPyConnection]:
    folder = tmp_path_factory.mktemp("cluster")
    _kubectl("apply", "--filename=-", given=SHOP)
    _kubectl("apply", "--filename=-", given=PRICES)
    # Kubernetes only counts in seconds.
    time.sleep(2)
    _kubectl("apply", "--filename=-", given=PRICES.replace('f: "1"', 'f: "2"'))
    _kubectl("rollout", "status", "deployment/shelf", "--namespace=bookshop", "--timeout=180s")
    _kubectl("wait", "pod/till", f"--for={WORKS}", "--namespace=bookshop", "--timeout=180s")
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


def test_a_container_that_cannot_start_does_not_hide_the_logs_of_the_others(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    rows = connection.execute("SELECT DISTINCT body FROM logs WHERE service = 'till'").fetchall()

    assert {text for (text,) in rows} == {"the till is open", "the till works"}


def test_a_config_map_that_was_applied_again_is_an_edit(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    rows = connection.execute("""
        SELECT new_value FROM changes WHERE name = 'prices' AND action = 'updated'""").fetchall()

    assert rows == [(APPLIED_AGAIN,)]


def test_the_graph_leads_from_a_workload_to_its_permissions_and_storage(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    graph = build_graph(connection)

    assert nx.has_path(graph, "bookshop/Deployment/shelf", "bookshop/Role/look")
    assert graph.has_edge("bookshop/PersistentVolumeClaim/covers", "cluster/StorageClass/made-up")
