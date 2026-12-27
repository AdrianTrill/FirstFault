from pathlib import Path

import duckdb
import pytest

from firstfault.agent.investigation import Design, investigator
from firstfault.data.download import Incident
from firstfault.report.replay import build_replay
from firstfault.transcript import Transcript
from test_investigation import BANK, PAYMENT, ScriptedModel, judge_after_a_query, scripted_model


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_replay_shows_how_a_run_reached_its_answer(
    shop: Incident, shop_db: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    transcript = tmp_path / "run.jsonl"
    model: ScriptedModel = scripted_model(give_verdict=judge_after_a_query)
    await investigator(Design.FULL)(shop, model, Transcript(transcript))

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
