"""Investigates one collected incident, and shows what the model asks on the way."""

import json
from dataclasses import dataclass
from pathlib import Path

import typer
from stirrup.core.models import AssistantMessage, ToolCall

from firstfault.agent.answers import MAX_SUSPECTS, unwrap
from firstfault.agent.checklist import Checklist, OpenConclusion
from firstfault.agent.graph import build_graph
from firstfault.agent.investigation import PROMPTS, Case, tick_off, write_briefing
from firstfault.agent.timeline import build_timeline
from firstfault.data.load import load_incident
from firstfault.live.collect import read_gaps
from firstfault.live.kubectl import KINDS
from firstfault.live.report import WIDTH, write_report
from firstfault.model import Conversations
from firstfault.report.replay import Replay, build_replay
from firstfault.sandbox.database import open_locked
from firstfault.transcript import Transcript

ADVICE = Path(__file__).with_name("live.txt").read_text("utf-8")
CUT = """These logs are longer than what could be read. What is missing may still have happened:
{logs}

"""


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
    # Missing if nothing is to blame, or if it ran out of turns, because then the suspects have no
    # verdicts.
    replay: Replay | None


async def investigate(
    incident: Path, problem: str, client: Conversations, transcript: Transcript, max_turns: int
) -> Answer:
    """Work on one collected incident."""
    with open_locked(load_incident(incident, incident / "databases")) as connection:
        timeline = build_timeline(connection, with_logs=True)
        gaps = read_gaps(incident)
        briefing = write_briefing(timeline, with_edits_rule=False)
        if gaps.logs:
            missing = "\n".join(f"{pod}, before {start}" for pod, start in gaps.logs.items())
            briefing += CUT.format(logs=missing)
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
        # A refused kind also names its group, such as roles.rbac.authorization.k8s.io.
        refused = {kind.split(".")[0] for kind in gaps.kinds}
        advice = ADVICE.format(kinds=", ".join(kind for kind in KINDS if kind not in refused))
        task = PROMPTS["checklist"].format(limit=MAX_SUSPECTS) + advice
        checklist = Checklist(connection, case.shown, form=OpenConclusion)
        result = await tick_off(case, task, checklist)
        concluded = result.conclusion
        return Answer(
            report=write_report(connection, result, problem, gaps.logs),
            replay=build_replay(
                incident.name,
                transcript.path,
                connection,
                suspects=result.suspects,
                conclusion=concluded,
            )
            if isinstance(concluded, OpenConclusion) and concluded.root_causes
            else None,
        )


def _question(call: ToolCall) -> str:
    try:
        given = json.loads(call.arguments or "{}")
        named = unwrap(given.get("suspects") or given.get("root_causes") or [])
        text = given.get("sql") or given.get("entity") or ", ".join(who["name"] for who in named)
    # The tool itself tells the model what is wrong.
    except (AttributeError, KeyError, TypeError, ValueError):
        return call.name
    return _cut(" ".join(f"{call.name}: {text}".split()), WIDTH - len("  ..."))


def _cut(text: str, length: int) -> str:
    return text if len(text) <= length else f"{text[:length]}..."
