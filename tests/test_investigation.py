"""FirstFault's workflow, played by a scripted model on the made-up shop."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from stirrup.core.models import AssistantMessage, ChatMessage, Tool

from fakes import FakeModel, say, use
from firstfault.agent import toolbox
from firstfault.agent.investigation import Design, investigator
from firstfault.data.download import Incident
from firstfault.harness import MAX_TURNS
from firstfault.transcript import Transcript

pytestmark = pytest.mark.anyio

PAYMENT, BANK = "shop/Deployment/payment", "shop/Deployment/bank"
SUSPECTS = [
    {"name": PAYMENT, "claim": "Its bank address was broken.", "citations": ["changes:1"]},
    {"name": BANK, "claim": "It is down.", "citations": ["spans:4"]},
]
ROOT_CAUSE = {"name": PAYMENT, "claim": "It can't reach the bank.", "citations": ["changes:1"]}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class ScriptedModel(FakeModel):
    """Answers by the tool that ends the current step, because tests of suspects run in parallel."""

    def __init__(self, **steps: Callable[[str, int], AssistantMessage]) -> None:
        super().__init__()
        self.steps = steps

    def new_conversation(self) -> "ScriptedModel":
        return self

    async def generate(
        self, messages: list[ChatMessage], tools: dict[str, Tool[Any, Any]]
    ) -> AssistantMessage:
        self.calls.append((list(messages), tools))
        turn = sum(isinstance(message, AssistantMessage) for message in messages)
        [step] = [name for name in self.steps if name in tools]
        return self.steps[step](str(messages[1].content), turn)


def judge(prompt: str, _: int) -> AssistantMessage:
    if f"Suspect: {PAYMENT}" in prompt:
        return use("give_verdict", verdict="root_cause", reasoning="The address is wrong.")
    return use("give_verdict", verdict="symptom", reasoning="It is healthy.", caused_by=PAYMENT)


def judge_after_a_query(prompt: str, turn: int) -> AssistantMessage:
    return judge(prompt, turn) if turn else use("run_sql", sql="SELECT 1")


def scripted_model(**changed: Callable[[str, int], AssistantMessage]) -> ScriptedModel:
    """Play a run that goes well, except for the steps that a test changes."""
    steps: dict[str, Callable[[str, int], AssistantMessage]] = {
        "list_suspects": lambda *_: use("list_suspects", suspects=SUSPECTS),
        "give_verdict": judge,
        "name_root_causes": lambda *_: use("name_root_causes", root_causes=[ROOT_CAUSE]),
    }
    return ScriptedModel(**(steps | changed))


def names(answer: str | None) -> list[str]:
    return [factor["name"] for factor in json.loads(answer or "")["contributing_factors"]]


async def test_steps_narrow_the_suspects_down_to_a_cited_root_cause(
    shop: Incident, tmp_path: Path
) -> None:
    model = scripted_model()

    outcome = await investigator(Design.FULL)(shop, model, Transcript(tmp_path / "run.jsonl"))

    assert names(outcome.drafts["suspects"]) == [PAYMENT, BANK]
    assert names(outcome.drafts["tests"]) == [PAYMENT]
    assert names(outcome.answer) == [PAYMENT]
    assert "new_value=http://bank:1" in (outcome.answer or "")
    messages, tools = model.calls[-1]
    assert set(tools) == {"name_root_causes"}
    decision = str(messages[1].content)
    assert f"{BANK}: symptom, caused by {PAYMENT}" in decision
    assert f"{PAYMENT} -> {BANK}" in decision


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
    unproven = ROOT_CAUSE | proof
    model = ScriptedModel(
        name_root_causes=lambda _, turn: use(
            "name_root_causes", root_causes=[ROOT_CAUSE if turn else unproven]
        )
    )

    outcome = await investigator(Design.TIMELINE)(shop, model, Transcript(tmp_path / "run.jsonl"))

    assert names(outcome.answer) == [PAYMENT]
    assert complaint in str(model.calls[1][0][-1].content)


async def test_rows_cited_only_in_the_text_count_as_proof(shop: Incident, tmp_path: Path) -> None:
    in_text = {"name": PAYMENT, "claim": "The address was broken (changes:1, spans:2)."}
    model = ScriptedModel(
        name_root_causes=lambda *_: use("name_root_causes", root_causes=[in_text])
    )

    outcome = await investigator(Design.TIMELINE)(shop, model, Transcript(tmp_path / "run.jsonl"))

    assert "[changes:1]" in (outcome.answer or "")
    assert "[spans:2]" in (outcome.answer or "")


async def test_without_a_decision_the_tested_suspects_are_the_answer(
    shop: Incident, tmp_path: Path
) -> None:
    model = scripted_model(name_root_causes=lambda *_: say("Thinking."))

    outcome = await investigator(Design.FULL)(shop, model, Transcript(tmp_path / "run.jsonl"))

    assert names(outcome.answer) == [PAYMENT]
    assert not outcome.finished


async def test_all_steps_together_never_exceed_the_turn_limit(
    shop: Incident, tmp_path: Path
) -> None:
    """The slowest possible run: every step uses all of its turns."""
    model = ScriptedModel(
        list_suspects=lambda _, turn: (
            use("list_suspects", suspects=SUSPECTS[:1] * 5) if turn == 39 else say("Thinking.")
        ),
        give_verdict=lambda *_: say("Thinking."),
        name_root_causes=lambda *_: say("Thinking."),
    )
    transcript = Transcript(tmp_path / "run.jsonl")

    outcome = await investigator(Design.FULL)(shop, model, transcript)

    assert transcript.turns == len(model.calls) == MAX_TURNS
    assert (outcome.answer, outcome.finished) == (None, False)


@pytest.mark.parametrize(
    ("design", "has_timeline"), [(Design.TOOLS, False), (Design.TIMELINE, True)]
)
async def test_only_later_designs_get_the_timeline(
    design: Design, has_timeline: bool, shop: Incident, tmp_path: Path
) -> None:
    model = ScriptedModel(
        name_root_causes=lambda *_: use("name_root_causes", root_causes=[ROOT_CAUSE])
    )

    await investigator(design)(shop, model, Transcript(tmp_path / "run.jsonl"))

    [(messages, tools)] = model.calls
    assert ("# THE TIMELINE" in str(messages[1].content)) is has_timeline
    assert set(tools) == {"run_sql", "show_dependencies", "name_root_causes"}


@pytest.mark.parametrize(
    ("design", "has_rule", "conversations"),
    [
        (Design.TIMELINE, False, 1),
        (Design.RULE, True, 1),
        (Design.STEPS, False, 4),
        (Design.FULL, True, 4),
    ],
)
async def test_designs_differ_in_the_rule_and_the_steps(
    design: Design, has_rule: bool, conversations: int, shop: Incident, tmp_path: Path
) -> None:
    model = scripted_model()

    await investigator(design)(shop, model, Transcript(tmp_path / "run.jsonl"))

    prompts = [str(messages[1].content) for messages, _ in model.calls]
    assert {"are one intervention" in prompt for prompt in prompts} == {has_rule}
    assert len(prompts) == conversations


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
    model = ScriptedModel(
        name_root_causes=lambda _, turn: (
            use("name_root_causes", root_causes=[ROOT_CAUSE])
            if turn
            else use("run_sql", **arguments)
        )
    )

    await investigator(Design.TOOLS)(shop, model, Transcript(tmp_path / "run.jsonl"))

    assert expected in str(model.calls[1][0][-1].content)
