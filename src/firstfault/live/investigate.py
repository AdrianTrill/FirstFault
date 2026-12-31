"""Investigates one collected incident, and shows what the model asks on the way."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import typer
from stirrup.core.models import AssistantMessage, Tool, ToolCall

from firstfault.agent.answers import MAX_SUSPECTS, unwrap
from firstfault.agent.checklist import Checklist, OpenConclusion
from firstfault.agent.describe import describe_tool
from firstfault.agent.graph import Graph, build_graph
from firstfault.agent.investigation import Case, Result, tick_off
from firstfault.agent.toolbox import sql_tool
from firstfault.data.load import load_incident
from firstfault.live.briefing import write_briefing
from firstfault.live.collect import Gaps, read_gaps
from firstfault.live.kubectl import GROUPS, KINDS
from firstfault.live.report import WIDTH, write_report
from firstfault.model import Conversations
from firstfault.report.replay import Replay, build_replay
from firstfault.sandbox.database import open_locked
from firstfault.transcript import Transcript

PROMPT = Path(__file__).with_name("prompt.txt").read_text("utf-8")
NO_PROBLEM = "They didn't say what goes wrong. Find out what does."
MOST_PODS = 20


class Narrator(Transcript):
    """Shows every question that the model asks while it works."""

    def assistant_message(
        self, turn: int, max_turns: int, assistant_message: AssistantMessage
    ) -> None:
        super().assistant_message(turn, max_turns, assistant_message)
        for block in assistant_message.blocks:
            if isinstance(block, ToolCall):
                typer.echo(typer.style(f"  {_question(block)}", dim=True))


@dataclass(frozen=True)
class Answer:
    report: str
    result: Result


async def investigate(
    incident: Path, problem: str, client: Conversations, transcript: Transcript, max_turns: int
) -> Answer:
    """Work on one collected incident."""
    with open_locked(load_incident(incident, incident / "databases")) as connection:
        gaps, graph = read_gaps(incident), build_graph(connection)
        briefing = write_briefing(connection, graph, problem) + _describe(gaps)
        case = Case(
            connection=connection,
            graph=graph,
            briefing=PROMPT.format(
                problem=problem or NO_PROBLEM,
                briefing=briefing,
                kinds=_name_kinds(gaps.kinds),
                limit=MAX_SUSPECTS,
            ),
            client=client,
            transcript=transcript,
            tools="",
            toolbox=_tools,
            max_turns=max_turns,
        )
        checklist = Checklist(connection, case.shown, form=OpenConclusion)
        result = await tick_off(case, "", checklist)
        return Answer(write_report(connection, result, problem, gaps), result)


def _name_kinds(missing: Sequence[str]) -> str:
    """Say which kinds were read. A missing one also names its group, such as routes.example.com."""
    own = {name for name, _, group in (kind.partition(".") for kind in missing) if group in GROUPS}
    others = [kind for kind in missing if kind.partition(".")[2] not in GROUPS]
    extensions = f"custom resources, except {', '.join(others)}" if others else "custom resources"
    return f"{', '.join(kind for kind in KINDS if kind not in own)}, and all {extensions}"


def _describe(gaps: Gaps) -> str:
    """What is missing may still have happened."""
    lines = [
        *(f"the log of {pod}, before {start}" for pod, start in gaps.logs.items()),
        *(
            f"the logs of {len(pods)} running pods, {_name_some(pods)}: {why}"
            for why, pods in gaps.unread.items()
        ),
        *(f"some objects: {why}" for why in gaps.failed),
        *(f"the {what}: {why}" for what, why in gaps.telemetry.items()),
    ]
    return "\n".join(["\n\nWHAT COULD NOT BE READ", *lines]) if lines else ""


def _name_some(pods: Sequence[str]) -> str:
    return ", ".join(pods[:MOST_PODS]) + " and others" * (len(pods) > MOST_PODS)


def _tools(
    connection: duckdb.DuckDBPyConnection, graph: Graph, shown: set[str]
) -> list[Tool[Any, None]]:
    return [describe_tool(connection, graph, shown), sql_tool(connection, shown)]


def draw(incident: Path, transcript: Path, result: Result) -> Replay | None:
    """Prepare the page, unless nothing is to blame or it ran out of turns.

    This comes after the answer, so that a mistake in here can't cost anyone an answer.
    """
    concluded = result.conclusion
    if not isinstance(concluded, OpenConclusion) or not concluded.root_causes:
        return None
    with open_locked(load_incident(incident, incident / "databases")) as connection:
        return build_replay(
            incident.name,
            transcript,
            connection,
            suspects=result.suspects,
            conclusion=concluded,
        )


def _question(call: ToolCall) -> str:
    try:
        given = json.loads(call.arguments or "{}")
        named = unwrap(given.get("suspects") or given.get("root_causes") or [])
        listed = [*(who["name"] for who in named), *unwrap(given.get("entities") or [])]
        text = given.get("sql") or given.get("entity") or ", ".join(listed)
    # The tool itself tells the model what is wrong.
    except (AttributeError, KeyError, TypeError, ValueError):
        return call.name
    return _cut(" ".join(f"{call.name}: {text}".split()), WIDTH - len("  ..."))


def _cut(text: str, length: int) -> str:
    return text if len(text) <= length else f"{text[:length]}..."
