"""Version 2 of the workflow, played by a scripted model on the made-up shop."""

import json
from pathlib import Path
from typing import Any

import pytest
from stirrup.core.models import AssistantMessage

from fakes import FakeModel, use
from firstfault.agent.investigation import Design, investigator
from firstfault.data.download import Incident
from firstfault.harness import MAX_TURNS
from firstfault.runs import Outcome
from firstfault.transcript import Transcript
from test_investigation import BANK, PAYMENT, ROOT_CAUSE, SUSPECTS, names

pytestmark = pytest.mark.anyio

# The bank's citation isn't in the timeline, so the model has to look it up first.
READ = use("run_sql", sql="SELECT row_id, service, status FROM spans")
LIST = use("list_suspects", suspects=SUSPECTS)
DROPPED = {"name": BANK, "verdict": "symptom", "reason": "Payment stopped calling it."}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def play(
    shop: Incident, tmp_path: Path, *replies: AssistantMessage
) -> tuple[Outcome, FakeModel]:
    model = FakeModel(READ, *replies)
    transcript = Transcript(tmp_path / "run.jsonl")
    outcome = await investigator(Design.CHECKLIST)(shop, model, transcript)
    assert transcript.turns <= MAX_TURNS
    return outcome, model


def conclude(*causes: dict[str, Any], **rest: Any) -> AssistantMessage:
    return use("name_root_causes", root_causes=causes, **rest)


async def test_a_run_lists_weighs_and_concludes(shop: Incident, tmp_path: Path) -> None:
    outcome, _ = await play(shop, tmp_path, LIST, conclude(ROOT_CAUSE, dropped=[DROPPED]))

    assert outcome.finished
    assert names(outcome.answer) == [PAYMENT]
    assert names(outcome.drafts["suspects"]) == [PAYMENT, BANK]


async def test_lists_that_are_sent_as_text_are_accepted(shop: Incident, tmp_path: Path) -> None:
    listed = use("list_suspects", suspects=json.dumps(SUSPECTS))
    concluded = use(
        "name_root_causes", root_causes=json.dumps([ROOT_CAUSE]), dropped=json.dumps([DROPPED])
    )

    outcome, _ = await play(shop, tmp_path, listed, concluded)

    assert outcome.finished
    assert names(outcome.answer) == [PAYMENT]


@pytest.mark.parametrize("rest", [{}, {"proven": False}])
async def test_an_answer_packed_into_its_first_field_is_accepted(
    shop: Incident, tmp_path: Path, rest: dict[str, bool]
) -> None:
    packed = f'{json.dumps([ROOT_CAUSE])}, "dropped": {json.dumps([DROPPED])}'
    concluded = use("name_root_causes", root_causes=packed + ("" if rest else "}"), **rest)

    outcome, _ = await play(shop, tmp_path, LIST, concluded)

    assert outcome.finished
    assert names(outcome.answer) == [PAYMENT]


async def test_a_cause_that_is_named_twice_counts_once(shop: Incident, tmp_path: Path) -> None:
    again = ROOT_CAUSE | {"claim": "The same, in other words."}

    outcome, _ = await play(shop, tmp_path, LIST, conclude(ROOT_CAUSE, again, dropped=[DROPPED]))

    assert names(outcome.answer) == [PAYMENT]
    assert "in other words" not in str(outcome.answer)


async def test_the_model_is_told_what_is_wrong_with_its_arguments(
    shop: Incident, tmp_path: Path
) -> None:
    nameless = {key: value for key, value in ROOT_CAUSE.items() if key != "name"}

    _, model = await play(shop, tmp_path, LIST, conclude(nameless, dropped=[DROPPED]))

    assert model.heard(3) == "Not valid. root_causes.0.name: Field required."


async def test_one_bad_entry_does_not_sink_the_list(shop: Incident, tmp_path: Path) -> None:
    bad = {"name": "bank-pod-1", "claim": "It is down.", "citations": ["spans:4"]}

    outcome, model = await play(shop, tmp_path, use("list_suspects", suspects=[bad, *SUSPECTS]))

    assert "'bank-pod-1' is not in the form" in model.heard(2)
    assert f"Kept: {PAYMENT}, {BANK}." in model.heard(2)
    assert names(outcome.drafts["suspects"]) == [PAYMENT, BANK]


async def test_a_summary_of_logs_is_no_evidence(shop: Incident, tmp_path: Path) -> None:
    cited = SUSPECTS[0] | {"citations": ["log_patterns:1"]}

    _, model = await play(shop, tmp_path, use("list_suspects", suspects=[cited]))

    assert "Read its example and cite logs:row_id" in model.heard(2)


async def test_no_suspect_is_dropped_without_a_reason(shop: Incident, tmp_path: Path) -> None:
    silent, complete = conclude(ROOT_CAUSE), conclude(ROOT_CAUSE, dropped=[DROPPED])

    outcome, model = await play(shop, tmp_path, LIST, silent, complete)

    assert f"Say what became of {BANK}." in model.heard(3)
    assert outcome.finished


async def test_a_suspect_cannot_be_named_and_dropped_at_once(
    shop: Incident, tmp_path: Path
) -> None:
    torn = conclude(ROOT_CAUSE, SUSPECTS[1], dropped=[DROPPED])

    outcome, model = await play(shop, tmp_path, LIST, torn)

    assert f"You named {BANK} as a root cause and also dropped it." in model.heard(3)
    assert names(outcome.answer) == [PAYMENT]


async def test_rows_that_the_model_never_read_are_no_evidence(
    shop: Incident, tmp_path: Path
) -> None:
    guessed = conclude(ROOT_CAUSE | {"citations": ["changes:1", "metrics:2"]}, dropped=[DROPPED])

    outcome, model = await play(shop, tmp_path, LIST, guessed)

    assert f"{PAYMENT}: you haven't read metrics:2." in model.heard(3)
    assert not outcome.finished
    assert "[changes:1]" in (outcome.answer or "")
    assert "metrics:2" not in (outcome.answer or "")


async def test_a_row_counts_once_the_model_has_read_it(shop: Incident, tmp_path: Path) -> None:
    look = use("run_sql", sql="SELECT max(row_id) AS latest FROM metrics WHERE row_id < 3")
    read = conclude(ROOT_CAUSE | {"citations": ["changes:1", "metrics:2"]}, dropped=[DROPPED])

    outcome, _ = await play(shop, tmp_path, LIST, look, read)

    assert outcome.finished
    assert "[metrics:2]" in (outcome.answer or "")


async def test_concluding_without_a_list_is_sent_back(shop: Incident, tmp_path: Path) -> None:
    _, model = await play(shop, tmp_path, conclude(ROOT_CAUSE))

    assert "List your suspects" in model.heard(2)


@pytest.mark.parametrize(
    ("replies", "lead"),
    [
        ([LIST], PAYMENT),
        ([LIST, conclude(SUSPECTS[1])], BANK),
    ],
)
async def test_a_run_that_never_concludes_still_names_its_best_lead(
    replies: list[AssistantMessage], lead: str, shop: Incident, tmp_path: Path
) -> None:
    outcome, _ = await play(shop, tmp_path, *replies)

    assert not outcome.finished
    assert names(outcome.answer) == [lead]


async def test_without_any_suspect_there_is_no_answer(shop: Incident, tmp_path: Path) -> None:
    outcome, _ = await play(shop, tmp_path)

    assert outcome == Outcome(answer=None, finished=False)
