"""Turns the transcript of one FirstFault run into data that the website can replay."""

import json
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, Literal

import duckdb
import networkx as nx
from pydantic import BaseModel

from firstfault.agent.answers import Diagnosis, Finding, Suspects, Verdict
from firstfault.agent.evidence import read_citation
from firstfault.agent.graph import Graph, build_graph
from firstfault.agent.investigation import failing_nodes
from firstfault.agent.timeline import Entry, collect_entries
from firstfault.agent.toolbox import find_node
from firstfault.runs import RunRecord

type Role = Literal["root cause", "suspect", "failing", "between"]


class Step(BaseModel):
    """How much work one step took, and the questions it asked."""

    name: str
    seconds: float
    turns: int
    queries: list[str]


class TestedSuspect(BaseModel):
    suspect: Finding
    verdict: Verdict | None
    step: Step | None


class Node(BaseModel):
    id: str
    role: Role
    # Left to right, from cause to effect.
    column: int


class Edge(BaseModel):
    source: str
    target: str
    why: str


class Reply(BaseModel):
    """What the standard agent answered on the same incident."""

    names: list[str]
    score: float


class Replay(BaseModel):
    incident: str
    seconds: float
    timeline: list[Entry]
    listing: Step
    tests: list[TestedSuspect]
    decision: Step
    root_causes: list[Finding]
    nodes: list[Node]
    edges: list[Edge]
    rows: dict[str, str]
    standard_agent: list[Reply]


def build_replay(
    incident: str,
    transcript: Path,
    connection: duckdb.DuckDBPyConnection,
    baseline: Sequence[RunRecord],
) -> Replay:
    lines = [json.loads(line) for line in transcript.read_text().splitlines()]
    steps = {line["step"]: _step(line["step"], lines) for line in lines}
    suspects = Suspects.model_validate(_answer(lines, "suspects", "list_suspects")).suspects
    diagnosis = Diagnosis.model_validate(_answer(lines, "decide", "name_root_causes"))
    tests = []
    for suspect in suspects:
        verdict = _answer(lines, f"test {suspect.name}", "give_verdict")
        tests.append(
            TestedSuspect(
                suspect=suspect,
                verdict=Verdict.model_validate(verdict) if verdict else None,
                step=steps.get(f"test {suspect.name}"),
            )
        )
    graph = build_graph(connection)
    causes = [cause.name for cause in diagnosis.root_causes]
    nodes = _nodes(graph, causes, [s.name for s in suspects], failing_nodes(connection, graph))
    shown = {node.id for node in nodes}
    # The database returns ties in any order. Sorting them keeps the saved file the same.
    entries = sorted(collect_entries(connection), key=lambda entry: (entry.start, entry.ref))
    links = sorted(graph.edges(data=True), key=lambda link: link[:2])
    cited = {ref for suspect in suspects for ref in suspect.citations}
    cited |= {ref for cause in diagnosis.root_causes for ref in cause.citations}
    return Replay(
        incident=incident,
        seconds=lines[-1]["seconds"],
        timeline=entries,
        listing=steps["suspects"],
        tests=tests,
        decision=steps["decide"],
        root_causes=diagnosis.root_causes,
        nodes=nodes,
        edges=[
            Edge(source=source, target=target, why=data["why"])
            for source, target, data in links
            if {source, target} <= shown
        ],
        rows={ref: read_citation(connection, ref) or "" for ref in sorted(cited)},
        standard_agent=[
            Reply(names=[m.submitted_entity_name for m in run.score.matches], score=run.score.value)
            for run in baseline
            if run.incident == incident and run.score
        ],
    )


def _calls(lines: list[dict[str, Any]], step: str) -> Iterator[tuple[str, Any]]:
    for line in lines:
        if line["step"] == step and line["kind"] == "assistant":
            for block in line["content"]["blocks"]:
                if "arguments" in block:
                    arguments = block["arguments"]
                    yield (
                        block["name"],
                        json.loads(arguments) if isinstance(arguments, str) else arguments,
                    )


def _answer(lines: list[dict[str, Any]], step: str, tool: str) -> Any:
    """Return the last answer of a step, because earlier ones were sent back."""
    return next((args for name, args in reversed([*_calls(lines, step)]) if name == tool), None)


def _step(name: str, lines: list[dict[str, Any]]) -> Step:
    own = [line for line in lines if line["step"] == name]
    return Step(
        name=name,
        seconds=round(own[-1]["seconds"] - own[0]["seconds"], 1),
        turns=sum(line["kind"] == "assistant" for line in own),
        queries=[args.get("sql", "") for tool, args in _calls(lines, name) if tool == "run_sql"],
    )


def _nodes(graph: Graph, causes: list[str], suspects: list[str], failing: set[str]) -> list[Node]:
    """Keep the root cause, the suspects, the failing services and what lies between them."""
    targets = {node for name in causes if (node := find_node(graph, name))}
    others = {node for name in suspects if (node := find_node(graph, name))} - targets
    kept = targets | others
    for source in failing:
        for target in targets | others:
            if nx.has_path(graph, source, target):
                kept |= set(nx.shortest_path(graph, source, target))
    roles: dict[str, Role] = {
        **dict.fromkeys(kept, "between"),
        **dict.fromkeys(kept & failing, "failing"),
        **dict.fromkeys(others, "suspect"),
        **dict.fromkeys(targets, "root cause"),
    }
    columns = _columns(graph.subgraph(kept))
    return [Node(id=node, role=role, column=columns[node]) for node, role in sorted(roles.items())]


def _columns(graph: Graph) -> dict[str, int]:
    """Put every entity to the right of all it depends on. Entities in a loop share a column."""
    loops = nx.condensation(graph.reverse())
    return {
        node: column
        for column, generation in enumerate(nx.topological_generations(loops))
        for loop in generation
        for node in loops.nodes[loop]["members"]
    }
