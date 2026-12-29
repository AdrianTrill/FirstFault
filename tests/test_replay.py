import json
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import pytest

from fakes import FakeModel, use
from firstfault.agent.investigation import Design, investigator
from firstfault.agent.timeline import Entry
from firstfault.data.download import Incident
from firstfault.report.replay import build_replay
from firstfault.runs import Outcome, RunRecord
from firstfault.scoring.score import Score
from firstfault.transcript import Transcript
from shop import POD
from test_checklist import DROPPED, LIST, conclude
from test_investigation import BANK, PAYMENT, ROOT_CAUSE, SUSPECTS

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def record(
    shop: Incident, path: Path, cause: Mapping[str, Any], dropped: Mapping[str, Any]
) -> Path:
    query = use("run_sql", sql="SELECT 1")
    model = FakeModel(query, LIST, query, query, conclude(dict(cause), dropped=[dropped]))
    await investigator(Design.CHECKLIST)(shop, model, Transcript(path))
    return path


def scored(incident: str, answer: str | None) -> RunRecord:
    return RunRecord(
        agent="baseline",
        incident=incident,
        repeat=1,
        model="fake",
        outcome=Outcome(answer=answer, finished=True),
        turns=1,
        seconds=1,
        input_tokens=0,
        output_tokens=0,
        public_cost_usd=0,
        score=Score(value=0),
    )


async def test_replay_shows_how_a_run_reached_its_answer(
    shop: Incident, shop_db: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    transcript = await record(shop, tmp_path / "run.jsonl", ROOT_CAUSE, DROPPED)

    replay = build_replay("Shop", transcript, shop_db, baseline=[])

    assert [(s.finding.name, s.verdict, s.reason) for s in replay.suspects] == [
        (PAYMENT, "root_cause", ROOT_CAUSE["claim"]),
        (BANK, "symptom", DROPPED["reason"]),
    ]
    assert [cause.name for cause in replay.root_causes] == [PAYMENT]
    assert replay.proven
    assert (replay.before_list.queries, replay.after_list.queries) == (1, 2)
    roles = {node.id: node.role for node in replay.nodes}
    assert (roles[PAYMENT], roles[BANK]) == ("root cause", "suspect")
    columns = {node.id: node.column for node in replay.nodes}
    assert all(columns[edge.target] < columns[edge.source] for edge in replay.edges)
    assert "new_value=http://bank:1" in replay.rows["changes:1"]
    assert replay.began == datetime(2025, 1, 1, 10, 5)
    assert [(edit.entity, edit.old, edit.new) for edit in replay.edits] == [
        (PAYMENT, "http://bank:8080", "http://bank:1")
    ]
    assert {node.id: node.vitals.events for node in replay.nodes}[PAYMENT] == [
        datetime(2025, 1, 1, 10, 6)
    ]


async def test_a_pod_is_shown_as_the_deployment_it_belongs_to(
    shop: Incident, shop_db: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    pod = {**ROOT_CAUSE, "name": f"shop/Pod/{POD}"}
    transcript = await record(shop, tmp_path / "run.jsonl", pod, DROPPED)

    replay = build_replay("Shop", transcript, shop_db, baseline=[])

    [suspect] = [suspect for suspect in replay.suspects if suspect.verdict == "root_cause"]
    assert (suspect.finding.name, suspect.node) == (pod["name"], PAYMENT)
    assert {node.id: node.role for node in replay.nodes}[PAYMENT] == "root cause"


async def test_replay_quotes_what_the_standard_agent_answered(
    shop: Incident, shop_db: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    transcript = await record(shop, tmp_path / "run.jsonl", ROOT_CAUSE, DROPPED)
    factor = {"name": BANK, "reasoning": "It is down.", "evidence": "Logs."}
    answer = json.dumps({"contributing_factors": [factor]})
    runs = [scored("Shop", answer), scored("Shop", None), scored("Another", answer)]

    replay = build_replay("Shop", transcript, shop_db, baseline=runs)

    assert [(r.names, r.explanation, r.score) for r in replay.standard_agent] == [
        ([BANK], "It is down.", 0.0),
        ([], "", 0.0),
    ]


@pytest.mark.parametrize(("cause", "carried"), [(0, False), (1, True)])
async def test_failures_travel_from_the_root_cause_to_what_depends_on_it(
    cause: int,
    carried: bool,
    shop: Incident,
    shop_db: duckdb.DuckDBPyConnection,
    tmp_path: Path,
) -> None:
    dropped = {"name": SUSPECTS[1 - cause]["name"], "verdict": "symptom", "reason": "A victim."}
    transcript = await record(shop, tmp_path / "run.jsonl", SUSPECTS[cause], dropped)

    replay = build_replay("Shop", transcript, shop_db, baseline=[])

    links = [(edge.source, edge.target, edge.carried_failure) for edge in replay.edges]
    assert links == [(PAYMENT, BANK, carried)]


async def test_replay_is_the_same_whatever_order_the_database_returns(
    shop: Incident,
    shop_db: duckdb.DuckDBPyConnection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    noon = datetime(2030, 1, 1, 12)
    swapped = [Entry(start=noon, source="event", ref=f"events:{row}", text="") for row in (2, 1)]
    monkeypatch.setattr("firstfault.report.replay.collect_entries", lambda _: swapped)
    transcript = await record(shop, tmp_path / "run.jsonl", ROOT_CAUSE, DROPPED)

    replay = build_replay("Shop", transcript, shop_db, baseline=[])

    assert [entry.ref for entry in replay.timeline] == ["events:1", "events:2"]
