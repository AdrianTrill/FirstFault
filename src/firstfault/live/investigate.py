"""Investigates one collected incident, and shows what the model asks on the way."""

import json
from pathlib import Path

import typer
from stirrup.core.models import AssistantMessage, ToolCall

from firstfault.agent.answers import MAX_SUSPECTS
from firstfault.agent.checklist import Checklist
from firstfault.agent.graph import build_graph
from firstfault.agent.investigation import PROMPTS, Case, tick_off, write_briefing
from firstfault.agent.timeline import build_timeline
from firstfault.data.load import load_incident
from firstfault.live.report import WIDTH, write_report
from firstfault.model import Conversations
from firstfault.sandbox.database import open_locked
from firstfault.transcript import Transcript


class Narrator(Transcript):
    """Shows every question that the model asks while it works."""

    def branch(self, step: str) -> "Narrator":
        return Narrator(self._path, step, self)

    def assistant_message(
        self, turn: int, max_turns: int, assistant_message: AssistantMessage
    ) -> None:
        super().assistant_message(turn, max_turns, assistant_message)
        for block in assistant_message.blocks:
            if isinstance(block, ToolCall):
                typer.echo(typer.style(f"  {_question(block)}", dim=True))


async def investigate(
    incident: Path, problem: str, client: Conversations, transcript: Transcript, max_turns: int
) -> str:
    """Work on one collected incident, and return the report."""
    with open_locked(load_incident(incident, incident / "databases")) as connection:
        briefing = write_briefing(build_timeline(connection), with_edits_rule=False)
        if problem:
            briefing += f"The person on call says: {problem}\n\n"
        case = Case(
            connection=connection,
            graph=build_graph(connection),
            briefing=briefing,
            client=client,
            transcript=transcript,
            max_turns=max_turns,
        )
        task = PROMPTS["checklist"].format(limit=MAX_SUSPECTS)
        return write_report(connection, await tick_off(case, task, Checklist(connection)))


def _question(call: ToolCall) -> str:
    try:
        arguments = json.loads(call.arguments or "{}")
    except ValueError:
        return call.name
    text = arguments.get("sql") or arguments.get("entity")
    if call.name == "list_suspects":
        text = ", ".join(str(suspect.get("name")) for suspect in arguments.get("suspects", []))
    return _cut(" ".join(f"{call.name}: {text or ''}".split()), WIDTH - len("  ..."))


def _cut(text: str, length: int) -> str:
    return text if len(text) <= length else f"{text[:length]}..."
