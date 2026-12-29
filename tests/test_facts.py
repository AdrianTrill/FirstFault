"""The facts that code gives the model: the timeline, the dependency graph and citations."""

import re

import duckdb
import networkx as nx
import pytest

from firstfault.agent.evidence import problems, quote, read_citation, shown_by
from firstfault.agent.graph import build_graph
from firstfault.agent.timeline import build_timeline

PAYMENT = "shop/Deployment/payment"
CHANGE = "changes:1"


def test_timeline_shows_the_change_before_the_failures_it_caused(
    shop_db: duckdb.DuckDBPyConnection,
) -> None:
    story = build_timeline(shop_db).split("\nTIMELINE\n")[1].splitlines()

    change, health, alert = (
        next(i for i, line in enumerate(story) if text in line)
        for text in (
            "http://bank:8080 -> http://bank:1",
            "payment errors 0% -> 50%",
            "ErrorRate on",
        )
    )
    assert change < health < alert


def test_timeline_names_restarts_and_the_edits_made_with_them(
    shop_db: duckdb.DuckDBPyConnection,
) -> None:
    timeline = build_timeline(shop_db)

    together = "(one of 2 edits to 2 objects made within a minute)"
    assert f"shop/Deployment/web was restarted {together}" in timeline
    assert f"http://bank:8080 -> http://bank:1 {together}" in timeline


def test_timeline_keeps_old_alerts_apart_and_drops_self_tests(
    shop_db: duckdb.DuckDBPyConnection,
) -> None:
    before, after = build_timeline(shop_db).split("\nTIMELINE\n")

    assert "CertificateExpiry" in before
    assert "CertificateExpiry" not in after
    assert "Watchdog" not in before + after


def test_every_timeline_line_can_be_cited(shop_db: duckdb.DuckDBPyConnection) -> None:
    citations = re.findall(r"\[(\w+:\d+)\]", build_timeline(shop_db))

    assert len(citations) > 5
    assert all(read_citation(shop_db, citation) for citation in citations)


@pytest.mark.parametrize(
    ("symptom", "cause", "route"),
    [
        ("shop/Deployment/web", "shop/ConfigMap/flags", ["shop/Deployment/payment"]),
        ("shop/Service/web", "shop/Deployment/bank", ["shop/Deployment/web", PAYMENT]),
        ("shop/Deployment/web", "cluster/Node/node-1", [PAYMENT]),
        ("shop/Deployment/web", "chaos/Schedule/slow-web", ["chaos/NetworkChaos/slow-web"]),
    ],
)
def test_graph_leads_from_symptom_to_cause(
    symptom: str, cause: str, route: list[str], shop_db: duckdb.DuckDBPyConnection
) -> None:
    graph = build_graph(shop_db)

    assert nx.shortest_path(graph, symptom, cause) == [symptom, *route, cause]
    assert not nx.has_path(graph, cause, symptom)


@pytest.mark.parametrize(
    ("name", "citations", "complaint"),
    [
        (PAYMENT, [CHANGE], None),
        ("payment", [CHANGE], "not in the form"),
        (PAYMENT, [CHANGE, "changes:99"], "no such rows: changes:99"),
        (PAYMENT, ["secrets:1"], "no such rows"),
        (PAYMENT, ["changes:1; DROP TABLE changes"], "no such rows"),
        ("shop/Deployment/web", [CHANGE], "none of the cited rows mentions 'web'"),
    ],
)
def test_root_causes_need_rows_that_exist_and_name_them(
    name: str, citations: list[str], complaint: str | None, shop_db: duckdb.DuckDBPyConnection
) -> None:
    found = problems(shop_db, name, citations)

    assert (complaint is None and not found) or (complaint and complaint in found[0])


@pytest.mark.parametrize(
    ("sql", "row", "shown"),
    [
        ("SELECT row_id AS r, body FROM logs", ["7", "took 12 ms"], {"logs:7"}),
        ("SELECT min(row_id), list(row_id) FROM spans", ["3", "[3, 5]"], {"spans:3", "spans:5"}),
        ("SELECT c.row_id FROM changes c, events e", ["2"], {"changes:2", "events:2"}),
        ("SELECT avg(duration_ms), max(time) FROM spans", ["4.5", "2026-01-01 10:00:00"], set()),
    ],
)
def test_a_query_shows_the_rows_whose_numbers_it_returns(
    sql: str, row: list[str], shown: set[str]
) -> None:
    assert shown_by(sql, [row]) == shown


def test_quoted_evidence_contains_the_row_itself(shop_db: duckdb.DuckDBPyConnection) -> None:
    assert "new_value=http://bank:1" in quote(shop_db, [CHANGE])
