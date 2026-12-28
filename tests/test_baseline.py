"""The baseline has to behave exactly as the rules page describes."""

from pathlib import Path

import pytest
from stirrup.core.models import TurnWarningMessage

from fakes import FakeModel, use
from firstfault.agent.investigation import PROMPTS
from firstfault.baseline.agent import PROMPT, investigate
from firstfault.baseline.with_rule import investigate_with_rule
from firstfault.data.download import Incident
from firstfault.runs import Outcome
from firstfault.transcript import Transcript

pytestmark = pytest.mark.anyio

ANSWER = '{"contributing_factors": []}'
WRITE_ANSWER = use("run_shell", cmd=f"printf '{ANSWER}' > agent_output.json")
FINISH = use("finish", reason="Done", paths=["/home/user/agent_output.json"])


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def files(incident: Path, tmp_path: Path) -> Incident:
    return Incident(snapshot=incident, databases=tmp_path)


async def test_gets_the_official_prompt_and_only_two_tools(files: Incident, tmp_path: Path) -> None:
    model = FakeModel(WRITE_ANSWER, FINISH)

    outcome = await investigate(files, model, Transcript(tmp_path / "run.jsonl"))

    messages, tools = model.calls[0]
    assert messages[-1].content == PROMPT
    assert set(tools) == {"run_shell", "finish"}
    assert outcome == Outcome(answer=ANSWER, finished=True)


async def test_stops_after_100_turns_with_warnings_in_the_last_20(
    files: Incident, tmp_path: Path
) -> None:
    model = FakeModel(WRITE_ANSWER)
    transcript = Transcript(tmp_path / "run.jsonl")

    outcome = await investigate(files, model, transcript)

    warned = [
        any(isinstance(m, TurnWarningMessage) for m in messages) for messages, _ in model.calls
    ]
    assert warned == [False] * 80 + [True] * 20
    assert transcript.turns == 100
    assert outcome == Outcome(answer=ANSWER, finished=False)


async def test_with_the_rule_only_the_rule_is_added(files: Incident, tmp_path: Path) -> None:
    model = FakeModel(WRITE_ANSWER, FINISH)

    await investigate_with_rule(files, model, Transcript(tmp_path / "run.jsonl"))

    messages, tools = model.calls[0]
    prompt = str(messages[-1].content)
    before, rule, after = prompt.partition(PROMPTS["edits_rule"].rstrip())
    assert rule
    assert before[:-1] + after == PROMPT
    assert set(tools) == {"run_shell", "finish"}
