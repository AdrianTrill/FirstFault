"""Turns the transcript of one FirstFault run into data that the website can replay."""

import json
from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import duckdb
import networkx as nx
from pydantic import BaseModel

from firstfault.agent.answers import Finding, Suspects
from firstfault.agent.checklist import Conclusion
from firstfault.agent.evidence import read_citation
from firstfault.agent.graph import Graph, build_graph
from firstfault.agent.timeline import Entry, collect_entries
from firstfault.agent.toolbox import find_node
from firstfault.report.vitals import Vitals, read_vitals
from firstfault.runs import RunRecord

FAILING = """
    SELECT DISTINCT subject FROM alerts WHERE severity <> 'none' AND subject <> ''
    UNION SELECT service FROM service_health
        GROUP BY service HAVING sum(errors) >= 0.05 * sum(calls) OR max(error_share) >= 0.2
"""

type Role = Literal["root cause", "suspect", "failing", "between"]
type Line = dict[str, Any]


class Step(BaseModel):
    """How much work a part of the run took."""

    seconds: float
    turns: int
    queries: int


class JudgedSuspect(BaseModel):
    finding: Finding
    verdict: Literal["root_cause", "symptom", "unrelated"]
    reason: str


class Node(BaseModel):
    id: str
    role: Role
    # Left to right, from cause to effect.
    column: int
    vitals: Vitals


class Edge(BaseModel):
    source: str
    target: str
    why: str
    carried_failure: bool


class Reply(BaseModel):
    """What the standard agent answered on the same incident, in its own words."""

    names: list[str]
    explanation: str
    score: float


class Replay(BaseModel):
    incident: str
    seconds: float
    timeline: list[Entry]
    before_list: Step
    after_list: Step
    suspects: list[JudgedSuspect]
    root_causes: list[Finding]
    # The first change or event that the root cause cites.
    began: datetime | None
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
    # Earlier lists and conclusions were sent back or replaced.
    listed_at, listed = [*_calls(lines, "list_suspects")][-1]
    _, concluded = [*_calls(lines, "name_root_causes")][-1]
    suspects = Suspects.model_validate(listed).suspects
    conclusion = Conclusion.model_validate(concluded)
    graph = build_graph(connection)
    causes = [cause.name for cause in conclusion.root_causes]
    began = _began(connection, conclusion.root_causes)
    places = _places(graph, causes, [s.name for s in suspects], _failing(connection, graph))
    nodes = [
        Node(id=node, role=role, column=column, vitals=read_vitals(connection, node, began))
        for node, role, column in places
    ]
    shown = {node.id for node in nodes}
    origins = {node.id for node in nodes if node.role == "root cause"}
    reached = origins.union(*(nx.ancestors(graph, origin) for origin in origins))
    # The database returns ties in any order. Sorting them keeps the saved file the same.
    entries = sorted(collect_entries(connection), key=lambda entry: (entry.start, entry.ref))
    links = sorted(graph.edges(data=True), key=lambda link: link[:2])
    cited = {ref for suspect in suspects for ref in suspect.citations}
    cited |= {ref for cause in conclusion.root_causes for ref in cause.citations}
    return Replay(
        incident=incident,
        seconds=lines[-1]["seconds"],
        timeline=entries,
        before_list=_step(lines[: listed_at + 1]),
        after_list=_step(lines[listed_at + 1 :]),
        suspects=[_judge(suspect, conclusion) for suspect in suspects],
        root_causes=conclusion.root_causes,
        began=began,
        nodes=nodes,
        edges=[
            Edge(source=source, target=target, why=data["why"], carried_failure=target in reached)
            for source, target, data in links
            if {source, target} <= shown
        ],
        rows={ref: read_citation(connection, ref) or "" for ref in sorted(cited)},
        standard_agent=[
            _reply(run, run.score.value)
            for run in baseline
            if run.incident == incident and run.score
        ],
    )


def _reply(run: RunRecord, score: float) -> Reply:
    factors = json.loads(run.outcome.answer or "{}").get("contributing_factors", [])
    return Reply(
        names=[factor["name"] for factor in factors],
        explanation=" ".join(factor["reasoning"] for factor in factors),
        score=score,
    )


def _calls(lines: Sequence[Line], tool: str) -> Iterator[tuple[int, Any]]:
    """Give the arguments of every call to a tool, with the number of its line."""
    for number, line in enumerate(lines):
        for block in line["content"]["blocks"] if line["kind"] == "assistant" else ():
            if "arguments" in block and block["name"] == tool:
                yield number, json.loads(block["arguments"])


def _judge(suspect: Finding, conclusion: Conclusion) -> JudgedSuspect:
    for dropped in conclusion.dropped:
        if dropped.name == suspect.name:
            return JudgedSuspect(finding=suspect, verdict=dropped.verdict, reason=dropped.reason)
    cause = next(cause for cause in conclusion.root_causes if cause.name == suspect.name)
    return JudgedSuspect(finding=suspect, verdict="root_cause", reason=cause.claim)


def _step(lines: Sequence[Line]) -> Step:
    return Step(
        seconds=round(lines[-1]["seconds"] - lines[0]["seconds"], 1),
        turns=sum(line["kind"] == "assistant" for line in lines),
        queries=sum(1 for _ in _calls(lines, "run_sql")),
    )


def _began(connection: duckdb.DuckDBPyConnection, causes: Sequence[Finding]) -> datetime | None:
    refs = [ref for cause in causes for ref in cause.citations]
    times = [
        time
        for table in ("changes", "events")
        for (time,) in connection.execute(
            f"SELECT time FROM {table} WHERE list_contains($refs, $table || ':' || row_id)",
            {"refs": refs, "table": table},
        ).fetchall()
    ]
    return min(times, default=None)


def _failing(connection: duckdb.DuckDBPyConnection, graph: Graph) -> set[str]:
    """Find the entities that alerts or error rates point at."""
    names = [name for (name,) in connection.execute(FAILING).fetchall()]
    return {node for name in names if (node := find_node(graph, name))}


def _places(
    graph: Graph, causes: list[str], suspects: list[str], failing: set[str]
) -> list[tuple[str, Role, int]]:
    """Keep the suspects, and the way from the root cause to the failing services."""
    targets = {node for name in causes if (node := find_node(graph, name))}
    others = {node for name in suspects if (node := find_node(graph, name))} - targets
    kept = targets | others
    for source in failing:
        for target in targets:
            if nx.has_path(graph, source, target):
                kept |= set(nx.shortest_path(graph, source, target))
    roles: dict[str, Role] = {
        **dict.fromkeys(kept, "between"),
        **dict.fromkeys(others, "suspect"),
        **dict.fromkeys(kept & failing, "failing"),
        **dict.fromkeys(targets, "root cause"),
    }
    columns = _columns(graph.subgraph(kept))
    return [(node, role, columns[node]) for node, role in sorted(roles.items())]


def _columns(graph: Graph) -> dict[str, int]:
    """Put every entity to the right of all it depends on. Entities in a loop share a column."""
    loops = nx.condensation(graph.reverse())
    return {
        node: column
        for column, generation in enumerate(nx.topological_generations(loops))
        for loop in generation
        for node in loops.nodes[loop]["members"]
    }
