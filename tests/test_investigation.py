"""One conversation without the checklist, played by a scripted model on the made-up shop."""

import json
from pathlib import Path
from typing import Any

import pytest

from fakes import FakeModel, use
from firstfault.agent import toolbox
from firstfault.agent.investigation import Design, investigator
from firstfault.data.download import Incident
from firstfault.transcript import Transcript

pytestmark = pytest.mark.anyio

PAYMENT, BANK = "shop/Deployment/payment", "shop/Deployment/bank"
SUSPECTS = [
    {"name": PAYMENT, "claim": "Its bank address was broken.", "citations": ["changes:1"]},
    {"name": BANK, "claim": "It is down.", "citations": ["spans:4"]},
]
ROOT_CAUSE = {"name": PAYMENT, "claim": "It can't reach the bank.", "citations": ["changes:1"]}
ANSWER = use("name_root_causes", root_causes=[ROOT_CAUSE])


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def names(answer: str | None) -> list[str]:
    return [factor["name"] for factor in json.loads(answer or "")["contributing_factors"]]


@pytest.mark.parametrize(
    ("proof", "complaint"),
    [
        ({"citations": ["changes:99"]}, "no such rows: changes:99"),
        ({"citations": []}, "cites no rows"),
        ({"citations": None, "claim": "Trust me."}, "cites no rows"),
    ],
)
async def test_a_root_cause_without_proof_is_sent_back(
    proof: dict[str, Any], complaint: str, shop: Incident, tmp_path: Path
) -> None:
    model = FakeModel(use("name_root_causes", root_causes=[ROOT_CAUSE | proof]), ANSWER)

    outcome = await investigator(Design.TIMELINE)(shop, model, Transcript(tmp_path / "run.jsonl"))

    assert names(outcome.answer) == [PAYMENT]
    assert "new_value=http://bank:1" in (outcome.answer or "")
    assert complaint in model.heard(1)


async def test_rows_cited_only_in_the_text_count_as_proof(shop: Incident, tmp_path: Path) -> None:
    in_text = {"name": PAYMENT, "claim": "The address was broken (changes:1, spans:2)."}
    model = FakeModel(use("name_root_causes", root_causes=[in_text]))

    outcome = await investigator(Design.TIMELINE)(shop, model, Transcript(tmp_path / "run.jsonl"))

    assert "[changes:1]" in (outcome.answer or "")
    assert "[spans:2]" in (outcome.answer or "")


@pytest.mark.parametrize(
    ("design", "has_timeline", "has_rule", "has_checklist"),
    [
        (Design.TOOLS, False, False, False),
        (Design.TIMELINE, True, False, False),
        (Design.RULE, True, True, False),
        (Design.CHECKLIST, True, True, True),
    ],
)
async def test_each_design_adds_one_part(
    design: Design,
    has_timeline: bool,
    has_rule: bool,
    has_checklist: bool,
    shop: Incident,
    tmp_path: Path,
) -> None:
    model = FakeModel(ANSWER)

    await investigator(design)(shop, model, Transcript(tmp_path / "run.jsonl"))

    messages, tools = model.calls[0]
    prompt = str(messages[1].content)
    assert ("# THE TIMELINE" in prompt) is has_timeline
    assert ("are one intervention" in prompt) is has_rule
    assert ("list_suspects" in tools) is has_checklist
    assert {"run_sql", "show_dependencies", "name_root_causes"} <= set(tools)


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({"sql": "SELECT name, kind FROM changes"}, "name | kind\npayment | Deployment"),
        ({"command": "SELECT 1 AS one"}, "one\n1"),
        ({"sql": "SELECT * FROM range(1000)"}, "only the first 50 rows are shown"),
        ({"sql": "SELECT * FROM nowhere"}, "SQL error"),
        ({"sql": "SELECT count(*) FROM range(10000000000000)"}, "SQL error: INTERRUPT"),
        ({"sql": "SELECT * FROM read_text('/etc/hosts')"}, "SQL error: Permission Error"),
    ],
)
async def test_sql_tool(
    arguments: dict[str, str],
    expected: str,
    shop: Incident,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(toolbox, "SQL_SECONDS", 0.5)
    model = FakeModel(use("run_sql", **arguments), ANSWER)

    await investigator(Design.TOOLS)(shop, model, Transcript(tmp_path / "run.jsonl"))

    assert expected in model.heard(1)
