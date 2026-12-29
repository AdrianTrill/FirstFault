"""Stirrup with the official prompt, a run_shell tool, a finish tool and a 100-turn limit."""

from collections.abc import Sequence
from pathlib import Path

from stirrup import Agent
from stirrup.core.exceptions import OutputTokenLimitError
from stirrup.core.models import LLMClient
from stirrup.tools.finish import SIMPLE_FINISH_TOOL

from firstfault.data.download import Incident
from firstfault.data.snapshot import SNAPSHOT_FILES
from firstfault.harness import MAX_TURNS
from firstfault.runs import Outcome
from firstfault.sandbox.container import OfflineSandbox
from firstfault.transcript import Transcript

PROMPT = Path(__file__).with_name("prompt.txt").read_text("utf-8")
ANSWER_FILE = "/home/user/agent_output.json"


async def investigate(
    incident: Incident,
    client: LLMClient,
    transcript: Transcript,
    prompt: str = PROMPT,
    files: Sequence[str] = SNAPSHOT_FILES,
) -> Outcome:
    sandbox = OfflineSandbox(incident.snapshot, files)
    agent = Agent(
        client,
        "baseline",
        max_turns=MAX_TURNS,
        tools=[sandbox],
        finish_tool=SIMPLE_FINISH_TOOL,
        logger=transcript,
    )
    # Stirrup would otherwise copy the whole incident into its cache after an unfinished run.
    async with agent.session(cache_on_interrupt=False) as session:
        try:
            finish, _, _ = await session.run(prompt)
        except OutputTokenLimitError:
            finish = None
        return Outcome(
            answer=await _read_answer(sandbox),
            finished=finish is not None,
            memory_kills=sandbox.memory_kills,
        )


async def _read_answer(sandbox: OfflineSandbox) -> str | None:
    """Take whatever the answer file holds at the end, even if the agent ran out of turns."""
    if not await sandbox.file_exists(ANSWER_FILE):
        return None
    return (await sandbox.read_file_bytes(ANSWER_FILE)).decode(errors="replace")
