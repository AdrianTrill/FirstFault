"""Runs FirstFault on one incident, in one conversation of at most 100 turns.

The version that took the final test on ITBench-AA had separate steps. It scored worse than a single
conversation, so it now only lives under the tag `frozen`.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import duckdb
from pydantic import BaseModel
from stirrup import Agent
from stirrup.core.exceptions import OutputTokenLimitError
from stirrup.core.models import Tool

from firstfault.agent.answers import (
    MAX_SUSPECTS,
    Finding,
    name_root_causes,
    to_official_answer,
)
from firstfault.agent.checklist import Checklist, Conclusion
from firstfault.agent.evidence import cited_in
from firstfault.agent.graph import Graph, build_graph
from firstfault.agent.timeline import build_timeline
from firstfault.agent.toolbox import make_tools
from firstfault.baseline.agent import PROMPT as OFFICIAL_PROMPT
from firstfault.data.download import Incident
from firstfault.data.load import load_incident
from firstfault.harness import MAX_TURNS, Investigate
from firstfault.model import Conversations
from firstfault.runs import Outcome
from firstfault.sandbox.database import open_locked
from firstfault.transcript import Transcript

PROMPTS = {
    path.stem: path.read_text("utf-8") for path in Path(__file__).parent.glob("prompts/*.txt")
}

# Both agents get the same rules, word for word.
RULES = (
    OFFICIAL_PROMPT[
        OFFICIAL_PROMPT.index("# RULES FOR INCLUSION") : OFFICIAL_PROMPT.index("# INVESTIGATION")
    ]
    .rsplit("====", 1)[0]
    .rstrip("=\n")
)


type Toolbox = Callable[[duckdb.DuckDBPyConnection, Graph, set[str]], list[Tool[Any, None]]]


class Design(StrEnum):
    """FirstFault and its simpler versions, which measure what each part adds."""

    TOOLS = "tools-only"
    TIMELINE = "with-timeline"
    RULE = "with-rule"
    CHECKLIST = "firstfault-2"

    @property
    def has_timeline(self) -> bool:
        return self is not Design.TOOLS

    @property
    def has_edits_rule(self) -> bool:
        return self in (Design.RULE, Design.CHECKLIST)


@dataclass
class Case:
    """What the model gets to work on."""

    connection: duckdb.DuckDBPyConnection
    graph: Graph
    briefing: str
    client: Conversations
    transcript: Transcript
    tools: str = PROMPTS["tools"]
    toolbox: Toolbox = make_tools
    max_turns: int = MAX_TURNS
    # The rows that the model has seen, such as changes:12.
    shown: set[str] = field(init=False)

    def __post_init__(self) -> None:
        self.shown = cited_in(self.briefing)

    async def ask[Answer: BaseModel](
        self, task: str, answer: Tool[Answer, None], also: Sequence[Tool[Any, None]] = ()
    ) -> Answer | None:
        """Hold the conversation, and return its structured answer if it reached one."""
        agent = Agent(
            self.client.new_conversation(),
            "firstfault",
            max_turns=self.max_turns,
            tools=[*self.toolbox(self.connection, self.graph, self.shown), *also],
            finish_tool=answer,
            logger=self.transcript,
        )
        try:
            result, _, _ = await agent.run(f"{self.briefing}{self.tools}{task}")
        except OutputTokenLimitError:
            return None
        return result


@dataclass(frozen=True)
class Result:
    """What FirstFault found: its root causes, and every suspect it had listed."""

    root_causes: list[Finding]
    suspects: list[Finding]
    conclusion: Conclusion | None

    @property
    def finished(self) -> bool:
        return self.conclusion is not None


async def tick_off(case: Case, task: str, checklist: Checklist) -> Result:
    """List suspects, try to prove each wrong, weigh them and conclude."""
    conclusion = await case.ask(
        task, checklist.name_root_causes(), also=[checklist.list_suspects()]
    )
    conclusion = conclusion or checklist.draft
    causes = conclusion.root_causes if conclusion else checklist.best_lead()
    return Result(causes, checklist.suspects, conclusion)


def investigator(design: Design) -> Investigate:
    async def investigate(
        incident: Incident, client: Conversations, transcript: Transcript
    ) -> Outcome:
        with open_locked(load_incident(incident.snapshot, incident.databases)) as connection:
            timeline = build_timeline(connection) if design.has_timeline else ""
            case = Case(
                connection=connection,
                graph=build_graph(connection),
                briefing=write_briefing(timeline, with_edits_rule=design.has_edits_rule),
                client=client,
                transcript=transcript,
            )
            return await (_tick_off(case) if design is Design.CHECKLIST else _solve(case))

    return investigate


def write_briefing(timeline: str, *, with_edits_rule: bool) -> str:
    section = PROMPTS["timeline"].format(entries=timeline) if timeline else ""
    return (
        PROMPTS["briefing"]
        .replace("{timeline}", section)
        .replace("{rules}", RULES)
        .replace("{edits_rule}", PROMPTS["edits_rule"] if with_edits_rule else "")
    )


async def _tick_off(case: Case) -> Outcome:
    task = PROMPTS["checklist"].format(limit=MAX_SUSPECTS)
    result = await tick_off(case, task, Checklist(case.connection, case.shown))
    listed = to_official_answer(case.connection, result.suspects)
    answer = to_official_answer(case.connection, result.root_causes)
    return Outcome(
        answer=answer if result.root_causes else None,
        finished=result.finished,
        drafts={"suspects": listed} if result.suspects else {},
    )


async def _solve(case: Case) -> Outcome:
    """Answer without a checklist, to measure what it adds."""
    diagnosis = await case.ask(PROMPTS["solve"], name_root_causes(case.connection))
    if diagnosis is None:
        return Outcome(answer=None, finished=False)
    answer = to_official_answer(case.connection, diagnosis.root_causes)
    return Outcome(answer=answer, finished=True)
