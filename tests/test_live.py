"""Collecting a running cluster, tested with a stand-in for kubectl."""

import re
from base64 import b64encode
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from io import BytesIO
from itertools import groupby
from pathlib import Path
from urllib.error import URLError

import duckdb
import pytest
from stirrup.core.models import AssistantMessage, ToolCall

from cluster import EDIT, Cluster, config_map, deployment, plain, replica_sets
from fakes import FakeModel, use
from firstfault.agent.evidence import TABLES
from firstfault.agent.graph import build_graph
from firstfault.agent.timeline import build_timeline
from firstfault.data.load import load_incident
from firstfault.live import logs, telemetry
from firstfault.live.certificates import valid_until
from firstfault.live.collect import Gaps, Scope, collect, read_gaps, record_objects
from firstfault.live.history import REVISION, earlier_versions
from firstfault.live.investigate import Narrator, draw, investigate
from firstfault.live.kubectl import BUILT_IN, MOST_OF_A_KIND, ClusterError, Kubectl
from firstfault.live.report import SENTENCES, describe
from firstfault.live.settle import wait_for_effects
from firstfault.sandbox.database import open_locked

SCOPE = Scope(minutes=60)
# Both were made for these tests. One expired in 2020, and one lasts until 2060.
CERTIFICATE = (
    "MIIBCjCBsaADAgECAgEHMAoGCCqGSM49BAMCMA8xDTALBgNVBAMMBHNob3AwHhcNMjAwMTAxMDAwMDAwWhcNMjAwMjAx"
    "MDAwMDAwWjAPMQ0wCwYDVQQDDARzaG9wMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEsG94O9R5zUDDkPbuFcwe7Klv"
    "d7BLDT5c/k5pjyfTEFjkkSUWnF//kXofWMozm6EM6efo9anADxGqu/eK4fT8sjAKBggqhkjOPQQDAgNIADBFAiEAj3KW"
    "3JtVv1qgNZlodaKBrpNBwqS+R676iBKYZwj4OYoCIHkPQHLphlQvGIXyBks8sxo1UiJUkxInwr848Oz1drS4"
)
LASTING = (
    "MIIBCzCBs6ADAgECAgEHMAoGCCqGSM49BAMCMA8xDTALBgNVBAMMBHNob3AwIBcNMzAwMTAxMDAwMDAwWhgPMjA2MDAy"
    "MDEwMDAwMDBaMA8xDTALBgNVBAMMBHNob3AwWTATBgcqhkjOPQIBBggqhkjOPQMBBwNCAASwb3g71HnNQMOQ9u4VzB7s"
    "qW93sEsNPlz+TmmPJ9MQWOSRJRacX/+Reh9YyjOboQzp5+j1qcAPEaq794rh9PyyMAoGCCqGSM49BAMCA0cAMEQCIF0Q"
    "MJT3ShEyzJanadlatj88ueXteYMgTKD3S+c5SsgbAiBaECPoxRRNoyKFxA0EypBQJWI0GFJFl31u8m7Eu0El4Q=="
)
WEB, FLAGS = "shop/Deployment/web", "shop/ConfigMap/flags"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def connection(cluster: Cluster, tmp_path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    cluster.show([*_objects(cluster), config_map("on", version="2", edited=EDIT)])
    collect(Kubectl(), SCOPE, tmp_path / "incident", tmp_path / "recording.jsonl")
    with open_locked(load_incident(tmp_path / "incident", tmp_path)) as opened:
        yield opened


def _objects(cluster: Cluster) -> list[dict[str, object]]:
    bodies = [body for body in Kubectl().objects() if body["kind"] in ("Deployment", "ReplicaSet")]
    return [*bodies]


def _edits(connection: duckdb.DuckDBPyConnection) -> list[tuple[str, ...]]:
    return connection.execute("""
        SELECT strftime(time, '%Y-%m-%dT%H:%M:%SZ'), name, field, old_value, new_value
        FROM changes WHERE action = 'updated' ORDER BY row_id""").fetchall()


def test_old_replica_sets_show_what_was_edited_and_when(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    field = "spec.template.spec.containers[web].env[CART_ADDR].value"

    assert (EDIT, "web", field, "cart:80", "cart:81") in _edits(connection)


def test_other_edits_are_dated_even_without_the_old_value(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    assert (EDIT, "flags", "data.checkout", "(not recorded)", "on") in _edits(connection)


def test_a_recording_supplies_the_old_value_and_invents_no_changes(
    cluster: Cluster, tmp_path: Path
) -> None:
    recording = tmp_path / "recording.jsonl"
    cluster.show([config_map("off", version="1")])
    assert record_objects(Kubectl().objects(), recording) == 2
    assert record_objects(Kubectl().objects(), recording) == 0
    edited = f"{datetime.now(UTC) + timedelta(seconds=30):%Y-%m-%dT%H:%M:%SZ}"
    cluster.show([config_map("on", version="2", edited=edited)])

    collect(Kubectl(), SCOPE, tmp_path / "incident", recording)

    with open_locked(load_incident(tmp_path / "incident", tmp_path)) as connection:
        assert _edits(connection) == [(edited, "flags", "data.checkout", "off", "on")]


def test_what_an_earlier_investigation_saw_is_forgotten_once_it_is_gone(
    cluster: Cluster, tmp_path: Path
) -> None:
    recording = tmp_path / "recording.jsonl"
    collect(Kubectl(), SCOPE, tmp_path / "before", recording)
    old, now = recording.read_text(), f"{datetime.now(UTC):%Y-%m-%d}"
    recording.write_text(old.replace(f'["{now}', '["2020-01-01'))
    cluster.show([config_map("off", version="1")])

    collect(Kubectl(), SCOPE, tmp_path / "after", recording)

    with open_locked(load_incident(tmp_path / "after", tmp_path)) as connection:
        kinds = connection.execute("SELECT DISTINCT kind FROM objects ORDER BY kind").fetchall()
    assert kinds == [("ConfigMap",), ("Pod",)]


@pytest.mark.parametrize("off_limits", ["nodes", "everything"])
def test_a_cluster_can_be_read_with_limited_access(off_limits: str, cluster: Cluster) -> None:
    cluster.refuse(off_limits)
    kubectl = Kubectl(namespaces=("shop",))

    kinds = {body["kind"] for body in kubectl.objects()}

    assert kinds == {"ConfigMap", "Deployment", "Pod", "ReplicaSet"}
    assert kubectl.refused == {off_limits}


@pytest.mark.anyio
async def test_the_model_is_told_which_kinds_it_knows_nothing_about(
    cluster: Cluster, tmp_path: Path
) -> None:
    built_in = plain("ClusterRole", "view")
    built_in["metadata"]["labels"] = {BUILT_IN: "rbac-defaults"}
    cluster.show([deployment("web", 1), plain("ClusterRole", "own"), built_in])
    cluster.refuse("roles.rbac.authorization.k8s.io")
    model = FakeModel()

    collect(Kubectl(), SCOPE, tmp_path / "incident", tmp_path / "recording.jsonl")
    await investigate(tmp_path / "incident", "", model, Narrator(tmp_path / "run.jsonl"), 1)

    with open_locked(load_incident(tmp_path / "incident", tmp_path)) as connection:
        roles = connection.execute("SELECT name FROM objects WHERE kind = 'ClusterRole'").fetchall()
    assert roles == [("own",)]
    [read] = re.findall(
        "These kinds of objects were read: (.*?)\\. ", str(model.calls[0][0][1].content)
    )
    assert "clusterroles" in read.split(", ")
    assert "roles" not in read.split(", ")


def test_the_graph_knows_permissions_and_storage(cluster: Cluster, tmp_path: Path) -> None:
    web = deployment("web", 1)
    web["spec"]["template"]["spec"]["serviceAccountName"] = "reader"
    binding = plain(
        "RoleBinding",
        "reader-can-look",
        roleRef={"kind": "Role", "name": "look"},
        subjects=[{"kind": "ServiceAccount", "name": "reader"}],
    )
    claim = plain("PersistentVolumeClaim", "files", spec={"storageClassName": "fast"})
    cluster.show([web, binding, claim])

    collect(Kubectl(), SCOPE, tmp_path / "incident", tmp_path / "recording.jsonl")

    with open_locked(load_incident(tmp_path / "incident", tmp_path)) as connection:
        graph = build_graph(connection)
    account = "shop/ServiceAccount/reader"
    assert graph.edges[WEB, account]["why"] == "runs as it"
    why = graph.edges[account, "shop/Role/look"]["why"]
    assert why == "has its permissions, through RoleBinding reader-can-look"
    assert graph.has_edge("shop/PersistentVolumeClaim/files", "cluster/StorageClass/fast")


def test_a_cluster_without_any_access_is_an_error(cluster: Cluster) -> None:
    cluster.refuse("everything")

    with pytest.raises(ClusterError, match="everything is forbidden"):
        Kubectl().objects()


def test_confidential_values_are_never_written_down(
    connection: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    written = [
        path.read_text() for path in tmp_path.rglob("*") if path.suffix in (".tsv", ".jsonl")
    ]

    assert len(written) == 6
    assert not any("planted-secret" in text for text in written)
    changed = [edit for edit in _edits(connection) if "DB_PASSWORD" in edit[2]]
    assert [edit[3][:7] for edit in changed] == ["(hidden"]
    assert changed[0][3] != changed[0][4]


def test_the_cluster_is_only_read_and_secrets_only_for_their_certificates(
    connection: duckdb.DuckDBPyConnection, cluster: Cluster
) -> None:
    assert {call.split()[0] for call in cluster.calls()} == {"api-resources", "get", "logs"}
    for call in cluster.calls():
        if "secret" in call:
            assert re.findall(r"\.data[^}]*", call) == [r".data.tls\.crt"]


@pytest.mark.parametrize(
    ("certificate", "end"),
    [(CERTIFICATE, "2020-02-01T00:00:00Z"), (LASTING, "2060-02-01T00:00:00Z")],
)
def test_a_certificate_tells_until_when_it_is_valid(certificate: str, end: str) -> None:
    pem = f"-----BEGIN CERTIFICATE-----\n{certificate}\n-----END CERTIFICATE-----\n"

    assert valid_until(b64encode(pem.encode()).decode()) == end
    for broken in (pem[:90] + pem[180:], "no certificate"):
        assert not valid_until(b64encode(broken.encode()).decode())


def test_custom_resources_are_read_but_not_the_books_of_extensions(cluster: Cluster) -> None:
    routes = [plain("Route", f"route-{number}") for number in range(MOST_OF_A_KIND + 1)]
    cluster.extend({"routes.example.com": routes, "ciliumendpoints.cilium.io": []})

    found = [body["metadata"]["name"] for body in Kubectl().objects() if body["kind"] == "Route"]

    assert found == [route["metadata"]["name"] for route in routes[:MOST_OF_A_KIND]]
    assert not any("cilium" in call for call in cluster.calls())


def test_logs_belong_to_the_deployment_behind_the_pod(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    rows = connection.execute("""
        SELECT strftime(time, '%Y-%m-%dT%H:%M:%SZ'), service, pod, severity, body FROM logs
        """).fetchall()

    assert rows == [(EDIT, "web", "web-2-abc12", "ERROR", "ERROR cannot reach cart:81")]


def test_one_odd_line_among_thousands_is_pointed_out(cluster: Cluster, tmp_path: Path) -> None:
    lines = [f"{EDIT} INFO GET /cart/{number} took {number} ms" for number in range(9000)]
    lines[4000] = f"{EDIT} ERROR No free connection after 30s"
    (cluster.folder / "logs.txt").write_text("\n".join(lines))

    collect(Kubectl(), SCOPE, tmp_path / "incident", tmp_path / "recording.jsonl")

    with open_locked(load_incident(tmp_path / "incident", tmp_path)) as connection:
        patterns = connection.execute("SELECT lines, pattern FROM log_patterns ORDER BY lines")
        assert patterns.fetchall() == [
            (1, "ERROR No free connection after #"),
            (8999, "INFO GET /cart/# took # ms"),
        ]
        odd = "shop/web wrote 1 of its 9,000 lines like this: ERROR No free connection after 30s"
        assert f"[logs:4001] log: {odd}" in build_timeline(connection, with_logs=True)
    assert read_gaps(tmp_path / "incident") == Gaps()


@pytest.mark.anyio
async def test_everybody_is_told_which_logs_are_missing_their_beginning(
    cluster: Cluster, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(logs, "LINES_PER_POD", 2)
    monkeypatch.setattr(logs, "SHARED_LINES", 5)
    lines = [f"2025-01-01T10:00:0{second}Z INFO tick" for second in range(9)]
    (cluster.folder / "logs.txt").write_text("\n".join(lines))
    suspect = {"name": WEB, "claim": "It is down.", "citations": ["objects:1"]}
    model = FakeModel(
        use("run_sql", sql="SELECT row_id FROM objects WHERE name = 'web'"),
        use("list_suspects", suspects=[suspect | {"citations": ["objects:1", "objects:2"]}]),
    )

    counts = collect(Kubectl(), SCOPE, tmp_path / "incident", tmp_path / "recording.jsonl")
    answer = await investigate(
        tmp_path / "incident", "", model, Narrator(tmp_path / "run.jsonl"), 3
    )

    assert counts["log lines"] == 5
    assert "shop/web-2-abc12, before 2025-01-01 10:00:04" in str(model.calls[0][0][1].content)
    assert "5 log lines, from 10:00:04 to 10:00:08" in " ".join(answer.report.split())
    assert "beginning is missing for the log of shop/web-2-abc12" in " ".join(answer.report.split())


@pytest.mark.anyio
async def test_it_is_a_fact_if_the_logs_of_a_running_pod_cannot_be_read(
    cluster: Cluster, tmp_path: Path
) -> None:
    refused = "dial tcp 10.0.0.1:10250: connect: connection refused"
    address = "https://10.0.0.1:10250/containerLogs/shop/web-3"
    (cluster.folder / "no-logs.txt").write_text(f'Error from server: Get "{address}": {refused}')
    states = [{"running": {}}, {"waiting": {"reason": "ContainerCreating"}}]
    pods = [
        plain(
            "Pod", f"web-{number}", status={"containerStatuses": [{"name": "web", "state": state}]}
        )
        for number, state in enumerate(states, 3)
    ]
    cluster.show([deployment("web", 2), *pods])
    suspect = {"name": WEB, "claim": "It is down.", "citations": ["objects:1"]}
    model = FakeModel(use("list_suspects", suspects=[suspect]))

    collect(Kubectl(), SCOPE, tmp_path / "incident", tmp_path / "recording.jsonl")
    answer = await investigate(
        tmp_path / "incident", "", model, Narrator(tmp_path / "run.jsonl"), 1
    )

    assert read_gaps(tmp_path / "incident") == Gaps(unread={refused: ["shop/web-3"]})
    assert f"1 running pods, shop/web-3: {refused}" in str(model.calls[0][0][1].content)
    assert "The logs of 1 running pods could not be read" in " ".join(answer.report.split())


def test_a_fresh_edit_gets_time_to_show_its_effects(
    cluster: Cluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    waited: list[float] = []
    said: list[str] = []
    monkeypatch.setattr("time.sleep", waited.append)
    recent = f"{datetime.now(UTC) - timedelta(seconds=30):%Y-%m-%dT%H:%M:%SZ}"
    book = plain("IPAMBlock", "10-0-0-0-26")
    managers = [{"manager": "Go-http-client", "time": recent}]
    book["metadata"] |= {"creationTimestamp": recent, "managedFields": managers}
    cluster.show([*_objects(cluster), book])
    wait_for_effects(Kubectl(), said.append)
    assert not waited

    cluster.show([*_objects(cluster), config_map("on", version="2", edited=recent)])
    wait_for_effects(Kubectl(), said.append)

    assert waited == [pytest.approx(90, abs=5)]
    assert "ConfigMap flags was edited" in said[0]


def test_a_cluster_that_cannot_be_read_is_reported_in_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ClusterError, match="kubectl is not installed"):
        Kubectl().objects()

    script = "#!/bin/sh\necho trying again >&2\necho no such context >&2\nexit 1\n"
    (tmp_path / "kubectl").write_text(script)
    (tmp_path / "kubectl").chmod(0o755)
    with pytest.raises(ClusterError, match=r"^no such context$"):
        Kubectl("missing").objects()


@pytest.mark.anyio
async def test_the_report_names_the_cause_with_its_evidence(
    connection: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    [row] = connection.execute("SELECT row_id FROM changes WHERE field LIKE '%CART%'").fetchall()
    cause = {"name": WEB, "claim": "It calls a closed port.", "citations": [f"changes:{row[0]}"]}
    other = {"name": FLAGS, "claim": "It was edited.", "citations": ["events:1", "changes:1"]}
    guessed = other | {"citations": [*other["citations"], "objects:1"]}
    model = FakeModel(
        use("list_suspects", suspects=[WEB, FLAGS]),
        use("list_suspects", suspects=[cause, guessed]),
        use(
            "name_root_causes",
            root_causes=[cause],
            dropped=[{"name": FLAGS, "verdict": "unrelated", "reason": "No service reads it."}],
            summary="web fails since its cart address was edited.",
            fix="Set CART_ADDR back to cart:80.",
        ),
    )

    answer = await investigate(
        tmp_path / "incident", "The shop is down", model, Narrator(tmp_path / "run.jsonl"), 40
    )

    report = answer.report
    assert report.startswith(
        "IN SHORT\n\n  web fails since its cart address was edited.\n\n"
        f"ROOT CAUSE\n\n  {WEB}\n    It calls a closed port."
    )
    assert "env[CART_ADDR].value: cart:80 -> cart:81" in " ".join(report.split())
    assert "POSSIBLE FIX, not tried\n\n  Set CART_ADDR back to cart:80." in report
    assert f"  {FLAGS} (unrelated)\n    No service reads it." in report
    assert "objects, 1 events and 1 log lines, from " in report
    assert "\n\nThe shop is down\n\n" in str(model.calls[0][0][1].content)
    replay = draw(tmp_path / "incident", tmp_path / "run.jsonl", answer.result)
    assert replay
    assert replay.proven
    assert replay.summary == "web fails since its cart address was edited."
    assert replay.fix == "Set CART_ADDR back to cart:80."
    assert [(edit.old, edit.new) for edit in replay.edits] == [("cart:80", "cart:81")]
    assert "changes:1" in replay.rows
    assert "objects:1" not in replay.rows
    signals = [node.vitals.signal for node in replay.nodes if node.id == WEB]
    assert [signal and signal.measure for signal in signals] == ["errors logged"]


@pytest.mark.anyio
async def test_nothing_is_blamed_if_everything_works(
    connection: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    [row] = connection.execute("SELECT row_id FROM changes WHERE field LIKE '%CART%'").fetchall()
    suspect = {"name": WEB, "claim": "It was edited.", "citations": [f"changes:{row[0]}"]}
    dropped = [{"name": WEB, "verdict": "unrelated", "reason": "It works."}]
    model = FakeModel(
        use("list_suspects", suspects=[suspect]),
        use("name_root_causes", dropped=dropped, instead="It works."),
        use(
            "name_root_causes",
            dropped=dropped,
            instead=f"The new address answers, see changes:{row[0]}.",
            not_found=["cart", "web", "bank"],
        ),
    )

    answer = await investigate(
        tmp_path / "incident", "web can't reach cart", model, Narrator(tmp_path / "run.jsonl"), 40
    )

    assert "say in instead what rows show" in model.heard(2)
    assert answer.report.startswith(
        "There is no cart in this cluster. This is what comes closest.\n\n"
        "NO FAULT FOUND IN THIS CLUSTER\n\n"
        "  The new address answers"
    )
    assert "env[CART_ADDR].value: cart:80 -> cart:81" in " ".join(answer.report.split())
    assert draw(tmp_path / "incident", tmp_path / "run.jsonl", answer.result) is None


@pytest.mark.anyio
async def test_a_conclusion_that_forgets_a_suspect_counts_if_the_turns_run_out(
    connection: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    [row] = connection.execute("SELECT row_id FROM changes WHERE field LIKE '%CART%'").fetchall()
    suspects = [
        {"name": WEB, "claim": "It was edited.", "citations": [f"changes:{row[0]}"]},
        {"name": FLAGS, "claim": "It was edited.", "citations": ["changes:1"]},
    ]
    dropped = [{"name": WEB, "verdict": "unrelated", "reason": 'It logs \\"ready\\".'}]
    instead = f"The new address answers, see changes:{row[0]}."
    model = FakeModel(
        use("run_sql", sql="SELECT row_id FROM changes"),
        use("list_suspects", suspects=suspects),
        use("name_root_causes", dropped=dropped, instead=instead),
    )

    answer = await investigate(
        tmp_path / "incident", "", model, Narrator(tmp_path / "run.jsonl"), max_turns=3
    )

    assert answer.report.startswith("NO FAULT FOUND IN THIS CLUSTER\n\n  The new address answers")
    assert 'It logs "ready".' in answer.report


@pytest.mark.anyio
async def test_the_page_shows_the_same_answer_as_the_terminal(
    connection: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    [row] = connection.execute("SELECT row_id FROM changes WHERE field LIKE '%CART%'").fetchall()
    web = {"name": WEB, "claim": "It was edited.", "citations": [f"changes:{row[0]}"]}
    flags = {"name": FLAGS, "claim": "It was edited.", "citations": ["changes:1"]}
    broken = ToolCall.from_provider(provider_id="1", name="name_root_causes", arguments="{web")
    model = FakeModel(
        use("run_sql", sql="SELECT row_id FROM changes"),
        use("list_suspects", suspects=[web, flags]),
        AssistantMessage(blocks=[broken]),
        use("name_root_causes", root_causes=[web]),
        use("name_root_causes", root_causes=[flags | {"citations": ["events:999"]}]),
    )

    answer = await investigate(
        tmp_path / "incident", "", model, Narrator(tmp_path / "run.jsonl"), max_turns=5
    )

    assert f"ROOT CAUSE\n\n  {WEB}" in answer.report
    replay = draw(tmp_path / "incident", tmp_path / "run.jsonl", answer.result)
    assert replay
    assert [cause.name for cause in replay.root_causes] == [WEB]


def test_spans_and_metrics_are_translated(monkeypatch: pytest.MonkeyPatch) -> None:
    span = {
        "traceID": "t1",
        "spanID": "s2",
        "processID": "p1",
        "operationName": "GetCart",
        "startTime": 1_000_000,
        "duration": 5,
        "references": [{"refType": "CHILD_OF", "spanID": "s1"}],
        "tags": [{"key": "error", "value": True}, {"key": "span.kind", "value": "client"}],
    }
    trace = {"traceID": "t1", "spans": [span], "processes": {"p1": {"serviceName": "web"}}}
    labels = {"__name__": "calls", "service_name": "web", "le": "+Inf", "span_name": "GetCart"}
    result = [{"metric": labels, "values": [[60, "7"]]}]
    replies = {"services": ["web", "cart"], "traces": [trace], "query_range": {"result": result}}

    def reply(url: str) -> dict[str, object]:
        return {"data": next(data for name, data in replies.items() if f"/{name}" in url)}

    monkeypatch.setattr(telemetry, "_get", reply)
    start = end = datetime(2025, 1, 1)

    [row] = telemetry.read_spans("http://jaeger/", start, end)
    [metric] = telemetry.read_metrics("http://prometheus", start, end)

    assert (row["ParentSpanId"], row["StatusCode"], row["Duration"]) == ("s1", "Error", 5000)
    assert row["Timestamp"] == "1970-01-01 00:00:01.000000"
    assert (metric["service_name"], metric["bucket_le"], metric["value"]) == ("web", "+Inf", "7")
    assert metric["tags"] == {"service_name": "web", "le": "+Inf", "span_name": "GetCart"}


def test_a_busy_monitoring_server_is_asked_again(monkeypatch: pytest.MonkeyPatch) -> None:
    alerts = BytesIO(b'{"data": {"alerts": [{"state": "firing"}]}}')
    replies: list[BytesIO | URLError] = [URLError("busy"), alerts, *[URLError("gone")] * 3]

    def reply(url: str, timeout: int) -> BytesIO:
        answer = replies.pop(0)
        if isinstance(answer, URLError):
            raise answer
        return answer

    monkeypatch.setattr("time.sleep", lambda _: None)
    monkeypatch.setattr(telemetry, "urlopen", reply)

    assert [*telemetry.read_alerts("http://prometheus")] == [{"state": "firing"}]
    with pytest.raises(ClusterError, match=r"^http://prometheus did not answer: .*gone"):
        next(telemetry.read_alerts("http://prometheus"))


ADDRESS = "spec.template.spec.containers.0.env.0.value"


def _at(minutes: int) -> str:
    return f"2025-01-01T10:{minutes:02}:00Z"


def _scaled(replica_set: str, old: int, new: int, minutes: int) -> dict[str, object]:
    direction = "up" if new > old else "down"
    message = f"Scaled {direction} replica set {replica_set} from {old} to {new}"
    metadata = {"resourceVersion": str(minutes)}
    return {"message": message, "lastTimestamp": _at(minutes), "metadata": metadata}


def _history(
    body: dict[str, object],
    *events: dict[str, object],
    path: str,
    revisions: dict[str, tuple[str, str]] | None = None,
) -> list[tuple[str, object]]:
    """The versions before now, reduced to one value."""
    old, new = replica_sets("web")
    for replica_set in (old, new):
        if revisions:
            earlier, current = revisions[replica_set["metadata"]["name"]]
            notes = {f"{REVISION}-history": earlier, REVISION: current}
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


def test_a_rollback_is_dated_by_its_own_edit() -> None:
    body = deployment("web", 1)
    body["metadata"]["creationTimestamp"] = _at(0)
    fields: dict[str, object] = {"f:spec": {"f:template": {"f:spec": {"f:containers": {}}}}}
    entry = {"manager": "kubectl-rollout", "time": _at(20), "fieldsV1": fields}
    body["metadata"]["managedFields"] = [entry]

    values = _history(body, path=ADDRESS, revisions={"web-1": ("1", "3"), "web-2": ("", "2")})

    assert values == [("00", "cart:80"), ("10", "cart:81"), ("20", "cart:80")]


def test_every_kind_of_row_can_be_described(shop_db: duckdb.DuckDBPyConnection) -> None:
    described = {table: describe(shop_db, f"{table}:1") for table in SENTENCES}

    assert all(described.values()), described
    assert set(SENTENCES) == set(TABLES)
    assert described["changes"].endswith("value: http://bank:8080 -> http://bank:1")


def test_events_from_before_the_period_are_left_out(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    rows = connection.execute("SELECT kind, reason, message FROM events").fetchall()

    assert rows == [("Pod", "Unhealthy", "Readiness probe failed")]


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
