"""Runs FirstFault on one incident. All steps together share the 100-turn limit."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import duckdb
import networkx as nx
from pydantic import BaseModel
from stirrup import Agent
from stirrup.core.exceptions import OutputTokenLimitError
from stirrup.core.models import Tool

from firstfault.agent.answers import (
    MAX_SUSPECTS,
    Finding,
    Verdict,
    give_verdict,
    list_suspects,
    name_root_causes,
    to_official_answer,
)
from firstfault.agent.checklist import Checklist, Conclusion
from firstfault.agent.evidence import quote
from firstfault.agent.graph import Graph, build_graph
from firstfault.agent.timeline import build_timeline
from firstfault.agent.toolbox import find_node, make_tools
from firstfault.baseline.agent import PROMPT as OFFICIAL_PROMPT
from firstfault.data.download import Incident
from firstfault.data.load import load_incident
from firstfault.harness import MAX_TURNS, Investigate
from firstfault.model import Conversations
from firstfault.runs import Outcome
from firstfault.sandbox.database import open_locked
from firstfault.transcript import Transcript

PROMPTS = {path.stem: path.read_text() for path in Path(__file__).parent.glob("prompts/*.txt")}
SUSPECT_TURNS = 40
TEST_TURNS = 15
DECIDE_TURNS = 5
SHOWN_PATHS = 6

# Both agents get the same rules, word for word.
RULES = (
    OFFICIAL_PROMPT[
        OFFICIAL_PROMPT.index("# RULES FOR INCLUSION") : OFFICIAL_PROMPT.index("# INVESTIGATION")
    ]
    .rsplit("====", 1)[0]
    .rstrip("=\n")
)

FAILING = """
    SELECT DISTINCT subject FROM alerts WHERE severity <> 'none' AND subject <> ''
    UNION SELECT service FROM service_health
        GROUP BY service HAVING sum(errors) >= 0.05 * sum(calls) OR max(error_share) >= 0.2
"""


class Design(StrEnum):
    """FirstFault and its simpler versions, which measure what each part adds."""

    TOOLS = "tools-only"
    TIMELINE = "with-timeline"
    RULE = "with-rule"
    STEPS = "with-steps"
    FULL = "firstfault"
    CHECKLIST = "firstfault-2"

    @property
    def has_timeline(self) -> bool:
        return self is not Design.TOOLS

    @property
    def has_edits_rule(self) -> bool:
        return self in (Design.RULE, Design.FULL, Design.CHECKLIST)

    @property
    def has_steps(self) -> bool:
        return self in (Design.STEPS, Design.FULL)


@dataclass
class Case:
    """What every step needs to know about the incident, and the turns that are left."""

    connection: duckdb.DuckDBPyConnection
    graph: Graph
    briefing: str
    client: Conversations
    transcript: Transcript
    tools: str = PROMPTS["tools"]
    max_turns: int = MAX_TURNS

    @property
    def turns_left(self) -> int:
        return self.max_turns - self.transcript.turns

    async def ask[Answer: BaseModel](
        self,
        step: str,
        task: str,
        answer: Tool[Answer, None],
        turns: int,
        *,
        look: bool = True,
        also: Sequence[Tool[Any, None]] = (),
    ) -> Answer | None:
        """Hold one conversation, and return its structured answer if it reached one.

        Without `look` it gets no tools for investigating, so all it can do is answer.
        """
        agent = Agent(
            self.client.new_conversation(),
            "firstfault",
            max_turns=turns,
            tools=[*make_tools(self.connection, self.graph), *also] if look else [],
            finish_tool=answer,
            logger=self.transcript.branch(step),
        )
        try:
            result, _, _ = await agent.run(f"{self.briefing}{self.tools if look else ''}{task}")
        except OutputTokenLimitError:
            return None
        return result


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
            if design is Design.CHECKLIST:
                return await _tick_off(case)
            return await (_work_through(case) if design.has_steps else _solve(case))

    return investigate


def write_briefing(timeline: str, *, with_edits_rule: bool) -> str:
    section = PROMPTS["timeline"].format(entries=timeline) if timeline else ""
    return (
        PROMPTS["briefing"]
        .replace("{timeline}", section)
        .replace("{rules}", RULES)
        .replace("{edits_rule}", PROMPTS["edits_rule"] if with_edits_rule else "")
    )


@dataclass(frozen=True)
class Result:
    """What version 2 found: its root causes, and every suspect it had listed."""

    root_causes: list[Finding]
    suspects: list[Finding]
    conclusion: Conclusion | None

    @property
    def finished(self) -> bool:
        return self.conclusion is not None


async def tick_off(case: Case, task: str, checklist: Checklist) -> Result:
    """Work through the checklist in one conversation that may use every turn."""
    conclusion = await case.ask(
        "checklist",
        task,
        checklist.name_root_causes(),
        case.turns_left,
        also=[checklist.list_suspects()],
    )
    causes = conclusion.root_causes if conclusion else checklist.best_lead()
    return Result(causes, checklist.suspects, conclusion)


async def _tick_off(case: Case) -> Outcome:
    task = PROMPTS["checklist"].format(limit=MAX_SUSPECTS)
    result = await tick_off(case, task, Checklist(case.connection))
    listed = to_official_answer(case.connection, result.suspects)
    answer = to_official_answer(case.connection, result.root_causes)
    return Outcome(
        answer=answer if result.root_causes else None,
        finished=result.finished,
        drafts={"suspects": listed} if result.suspects else {},
    )


async def _solve(case: Case) -> Outcome:
    """Answer in a single conversation, to measure what the steps add."""
    tool = name_root_causes(case.connection)
    diagnosis = await case.ask("solve", PROMPTS["solve"], tool, case.turns_left)
    if diagnosis is None:
        return Outcome(answer=None, finished=False)
    answer = to_official_answer(case.connection, diagnosis.root_causes)
    return Outcome(answer=answer, finished=True)


async def _work_through(case: Case) -> Outcome:
    """List suspects, test each one, then drop what is only a symptom."""
    task = PROMPTS["suspects"].format(limit=MAX_SUSPECTS)
    listed = await case.ask("suspects", task, list_suspects(case.connection), SUSPECT_TURNS)
    if listed is None:
        return Outcome(answer=None, finished=False)
    suspects = listed.suspects
    drafts = {"suspects": to_official_answer(case.connection, suspects)}

    turns = min(TEST_TURNS, (case.turns_left - DECIDE_TURNS) // len(suspects))
    verdicts = await asyncio.gather(*(_test(case, suspect, turns) for suspect in suspects))
    held = [s for s, v in zip(suspects, verdicts, strict=True) if v and v.verdict == "root_cause"]
    drafts["tests"] = to_official_answer(case.connection, held)

    task = PROMPTS["decide"].format(
        verdicts="\n".join(map(_describe, suspects, verdicts)),
        links=_links(case.graph, [suspect.name for suspect in suspects]),
    )
    tool = name_root_causes(case.connection)
    turns = min(DECIDE_TURNS, case.turns_left)
    diagnosis = await case.ask("decide", task, tool, turns, look=False)
    if diagnosis is None:
        return Outcome(answer=drafts["tests"] if held else None, finished=False, drafts=drafts)
    answer = to_official_answer(case.connection, diagnosis.root_causes)
    return Outcome(answer=answer, finished=True, drafts=drafts)


async def _test(case: Case, suspect: Finding, turns: int) -> Verdict | None:
    task = PROMPTS["test"].format(
        name=suspect.name,
        claim=suspect.claim,
        evidence=quote(case.connection, suspect.citations),
        paths=_paths(case, suspect.name),
    )
    return await case.ask(f"test {suspect.name}", task, give_verdict(), turns)


def failing_nodes(connection: duckdb.DuckDBPyConnection, graph: Graph) -> set[str]:
    """Find the entities that alerts or error rates point at."""
    names = [name for (name,) in connection.cursor().execute(FAILING).fetchall()]
    return {node for name in names if (node := find_node(graph, name))}


def _paths(case: Case, suspect: str) -> str:
    """Show how failing services depend on the suspect, shortest routes first."""
    target = find_node(case.graph, suspect)
    if target is None:
        return "The suspect is not in the graph."
    nodes = failing_nodes(case.connection, case.graph) - {target}
    routes = [
        nx.shortest_path(case.graph, node, target)
        for node in sorted(nodes)
        if nx.has_path(case.graph, node, target)
    ]
    if not routes:
        return f"None of the failing services depends on it: {', '.join(sorted(nodes)) or 'none'}."
    routes.sort(key=len)
    return "\n".join(" -> ".join(route) for route in routes[:SHOWN_PATHS])


def _links(graph: Graph, names: list[str]) -> str:
    nodes: dict[str, Any] = {name: find_node(graph, name) for name in names}
    links = [
        " -> ".join(nx.shortest_path(graph, nodes[one], nodes[other]))
        for one in names
        for other in names
        if one != other
        and nodes[one]
        and nodes[other]
        and nodes[one] != nodes[other]
        and nx.has_path(graph, nodes[one], nodes[other])
    ]
    return "\n".join(links) or "None of them depends on another."


def _describe(suspect: Finding, verdict: Verdict | None) -> str:
    if verdict is None:
        return f"- {suspect.name}: not settled. {suspect.claim} Rows: {suspect.citations}"
    cause = f", caused by {verdict.caused_by}" if verdict.caused_by else ""
    return (
        f"- {suspect.name}: {verdict.verdict}{cause}. {verdict.reasoning} Rows: {suspect.citations}"
    )
