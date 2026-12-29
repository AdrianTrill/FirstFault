"""Checking expected answers against the data, on small made-up clusters."""

import json
from collections.abc import Iterator
from typing import Any

import duckdb
import pytest

from firstfault.report.answers import Flaw, check_answer
from firstfault.report.corrected import correct, flaws_section
from firstfault.runs import RunRecord
from firstfault.scoring.ground_truth import Entity, GroundTruth
from test_report import run

EDITED, SOON, LATER = "2030-01-01 10:00:00", "2030-01-01 10:00:05", "2030-01-01 10:30:00"
RESTART = "spec.template.metadata.annotations.kubectl.kubernetes.io/restartedAt"
FLAGS = Entity(id="flags", kind="ConfigMap", namespace="shop", name="flags", root_cause=True)
POLICY = Entity(id="wall", kind="NetworkPolicy", namespace="shop", name="wall", root_cause=True)
WEB = Entity(id="web", kind="Pod", namespace="shop", filter=("web-.*",), root_cause=True)
NEVER_LOADED = "server copies flags only when it starts, and it didn't restart after the edit"


@pytest.fixture
def cluster() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE objects (
                kind TEXT, namespace TEXT, name TEXT, body TEXT, seen_at TIMESTAMP);
            CREATE TABLE events (kind TEXT, namespace TEXT, name TEXT, time TIMESTAMP);
            CREATE TABLE metrics (pod TEXT, time TIMESTAMP);
            CREATE TABLE changes (time TIMESTAMP, action TEXT, kind TEXT, namespace TEXT,
                name TEXT, field TEXT, new_value TEXT)""")
        yield connection


def record(cluster: duckdb.DuckDBPyConnection, kind: str, name: str, **spec: Any) -> None:
    row = [kind, "shop", name, json.dumps({"spec": spec}), EDITED]
    cluster.execute("INSERT INTO objects VALUES (?, ?, ?, ?, ?)", row)


def edit(cluster: duckdb.DuckDBPyConnection, kind: str, name: str, field: str, value: str) -> None:
    row = [SOON, "updated", kind, "shop", name, field, value]
    cluster.execute("INSERT INTO changes VALUES (?, ?, ?, ?, ?, ?, ?)", row)


def server(cluster: duckdb.DuckDBPyConnection, *, reads_it_live: bool) -> None:
    """A server of feature flags. Its init container copies the config map."""
    mounts = [{"name": "flags"}] if reads_it_live else [{"name": "copy"}]
    pod = {
        "volumes": [{"name": "flags", "configMap": {"name": "flags"}}, {"name": "copy"}],
        "initContainers": [{"volumeMounts": [{"name": "flags"}, {"name": "copy"}]}],
        "containers": [{"volumeMounts": mounts}],
    }
    record(cluster, "Deployment", "server", template={"spec": pod})
    record(cluster, "ConfigMap", "flags")
    cluster.execute("INSERT INTO metrics VALUES ('server-5d4f8c7b9f-x2x4z', ?)", [EDITED])


def check(cluster: duckdb.DuckDBPyConnection, *expected: Entity) -> Flaw | None:
    return check_answer(GroundTruth(document={}, groups=expected), cluster)


def test_an_edit_that_its_reader_never_loads_did_not_break_anything(
    cluster: duckdb.DuckDBPyConnection,
) -> None:
    server(cluster, reads_it_live=False)
    edit(cluster, "ConfigMap", "flags", "data.payment", "off")
    edit(cluster, "Deployment", "payment", RESTART, "now")

    flaw = check(cluster, FLAGS)

    assert flaw
    assert flaw.kind == "never loaded"
    assert flaw.instead == {"payment"}
    assert flaw.explanation.startswith(NEVER_LOADED)

    cluster.execute("INSERT INTO metrics VALUES ('server-6b8d7c5f4d-abcde', ?)", [LATER])
    assert check(cluster, FLAGS) is None


def test_an_edit_can_be_the_cause_if_its_reader_sees_it(
    cluster: duckdb.DuckDBPyConnection,
) -> None:
    server(cluster, reads_it_live=True)
    edit(cluster, "ConfigMap", "flags", "data.payment", "off")

    assert check(cluster, FLAGS) is None


def test_a_cause_must_have_been_recorded(cluster: duckdb.DuckDBPyConnection) -> None:
    record(cluster, "ConfigMap", "flags")
    unedited, unseen = check(cluster, FLAGS), check(cluster, POLICY)

    assert unedited
    assert unseen
    assert (unedited.kind, unedited.explanation) == (
        "not recorded",
        "no edit of flags was recorded",
    )
    assert unseen.explanation == "no NetworkPolicy was recorded"

    # The answer may only use an outdated name.
    record(cluster, "NetworkPolicy", "fence", ingress=[])
    assert check(cluster, POLICY) is None


@pytest.mark.parametrize(
    ("ingress", "blocks"), [([{}], False), ([{"ports": [{"port": 80}]}], True), ([], True)]
)
def test_an_empty_rule_blocks_nothing(
    ingress: list[Any], blocks: bool, cluster: duckdb.DuckDBPyConnection
) -> None:
    record(cluster, "NetworkPolicy", "wall", ingress=ingress)

    flaw = check(cluster, POLICY)

    assert (flaw is None) is blocks
    assert flaw is None or flaw.explanation == "wall allows all traffic"


def test_an_answer_must_not_leave_out_a_twin(cluster: duckdb.DuckDBPyConnection) -> None:
    for name in ("web", "cart"):
        record(cluster, "Deployment", name)
        edit(cluster, "Deployment", name, "spec.node", "nowhere")
    edit(cluster, "Deployment", "bank", "spec.node", "node-1")

    flaw = check(cluster, WEB)

    assert flaw
    assert (flaw.kind, flaw.explanation) == (
        "incomplete",
        "cart got the same edit as web, spec.node=nowhere",
    )


def answered(incident: str, score: float, agent: str, *names: str) -> RunRecord:
    record = run(incident, 1, score, agent)
    answer = json.dumps({"contributing_factors": [{"name": f"shop/{name}"} for name in names]})
    return record.model_copy(
        update={"outcome": record.outcome.model_copy(update={"answer": answer})}
    )


def test_a_corrected_answer_rewards_whoever_named_what_broke() -> None:
    flaw = Flaw(kind="never loaded", explanation=NEVER_LOADED, instead=frozenset({"payment"}))
    twin = Flaw(kind="incomplete", explanation="")
    runs = [
        answered("A", 0.0, "baseline", "Deployment/payment"),
        answered("A", 0.5, "baseline", "Pod/payment-5d4f8c7b9f-x2x4z", "ConfigMap/flags"),
        answered("A", 1.0, "firstfault", "ConfigMap/flags"),
        answered("B", 0.5, "firstfault", "Deployment/web"),
    ]

    scores = [run.score and run.score.value for run in correct(runs, {"A": flaw, "B": twin})]

    assert scores == [1.0, 0.5, 0.0, 0.5]


def test_the_report_compares_the_agents_with_and_without_flawed_answers() -> None:
    flaw = Flaw(kind="never loaded", explanation=NEVER_LOADED, instead=frozenset({"payment"}))
    runs = [
        *(answered(name, 0.0, "baseline", "Deployment/payment") for name in "AB"),
        *(answered(name, 1.0, "firstfault", "ConfigMap/flags") for name in "AB"),
    ]

    text = flaws_section(runs, {"A": flaw, "never played": flaw})

    assert "In 1 of 2 incidents" in text
    assert f"| A | never loaded | {NEVER_LOADED} |" in text
    assert "| baseline | 50.0% | +0.0 (-100.0 to +100.0) | 100.0% |" in text
    assert flaws_section(runs, {}) == ""
