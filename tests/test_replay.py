from datetime import datetime
from pathlib import Path

import duckdb
import pytest

from firstfault.agent.investigation import Design, investigator
from firstfault.agent.timeline import Entry
from firstfault.data.download import Incident
from firstfault.report.replay import build_replay
from firstfault.transcript import Transcript
from test_investigation import BANK, PAYMENT, ScriptedModel, judge_after_a_query, scripted_model


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def transcript(shop: Incident, tmp_path: Path) -> Path:
    path = tmp_path / "run.jsonl"
    model: ScriptedModel = scripted_model(give_verdict=judge_after_a_query)
    await investigator(Design.FULL)(shop, model, Transcript(path))
    return path


@pytest.mark.anyio
async def test_replay_shows_how_a_run_reached_its_answer(
    transcript: Path, shop_db: duckdb.DuckDBPyConnection
) -> None:
    replay = build_replay("Shop", transcript, shop_db, baseline=[])

    verdicts = {t.suspect.name: t.verdict.verdict for t in replay.tests if t.verdict}
    assert verdicts == {PAYMENT: "root_cause", BANK: "symptom"}
    assert [cause.name for cause in replay.root_causes] == [PAYMENT]
    assert [t.step.queries for t in replay.tests if t.step] == [["SELECT 1"], ["SELECT 1"]]
    roles = {node.id: node.role for node in replay.nodes}
    assert (roles[PAYMENT], roles[BANK]) == ("root cause", "suspect")
    columns = {node.id: node.column for node in replay.nodes}
    assert all(columns[edge.target] < columns[edge.source] for edge in replay.edges)
    assert "new_value=http://bank:1" in replay.rows["changes:1"]
    assert {PAYMENT, BANK} == {node for edge in replay.edges for node in (edge.source, edge.target)}


@pytest.mark.anyio
async def test_replay_is_the_same_whatever_order_the_database_returns(
    transcript: Path, shop_db: duckdb.DuckDBPyConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    noon = datetime(2030, 1, 1, 12)
    swapped = [Entry(start=noon, source="event", ref=f"events:{row}", text="") for row in (2, 1)]
    monkeypatch.setattr("firstfault.report.replay.collect_entries", lambda _: swapped)

    replay = build_replay("Shop", transcript, shop_db, baseline=[])

    assert [entry.ref for entry in replay.timeline] == ["events:1", "events:2"]
