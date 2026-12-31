"""Turns the transcript of one FirstFault run into data that a web page can replay."""

import json
from collections.abc import Iterator, Sequence
from contextlib import suppress
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import duckdb
import networkx as nx
from pydantic import BaseModel

from firstfault.agent.answers import Finding, Suspects
from firstfault.agent.checklist import Conclusion, OpenConclusion
from firstfault.agent.evidence import read_citation
from firstfault.agent.graph import Graph, build_graph
from firstfault.agent.timeline import Entry, collect_entries
from firstfault.report.places import Role, find_failing, locate, place
from firstfault.report.vitals import Vitals, read_vitals
from firstfault.runs import RunRecord

EDITS = """
    SELECT time, concat(coalesce(nullif(namespace, ''), 'cluster'), '/', kind, '/', name) AS entity,
        field, old_value AS old, new_value AS new
    FROM changes WHERE action = 'updated' AND list_contains($refs, 'changes:' || row_id)
    ORDER BY row_id
"""
# A quiet cluster may have none of these, but it always has objects.
RECORDED = """
    SELECT coalesce(min(time), seen), coalesce(max(time), seen) FROM (
        SELECT time FROM logs UNION ALL SELECT time FROM metrics UNION ALL SELECT time FROM events
    ) RIGHT JOIN (SELECT max(seen_at) AS seen FROM objects) ON true GROUP BY seen
"""
RAW_TABLES = ("alerts", "events", "objects", "logs", "spans", "metrics")
# How much of the time before the fault to show at least, to see what was normal.
CALM = timedelta(minutes=10)
LONGEST_VALUE = 500

type Verdict = Literal["root_cause", "symptom", "unrelated"]
type Line = dict[str, Any]


class Step(BaseModel):
    """How much work a part of the run took."""

    seconds: float
    turns: int
    queries: int


class JudgedSuspect(BaseModel):
    finding: Finding
    # Its place in the graph, where a pod counts as its deployment.
    node: str
    verdict: Verdict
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


class Edit(BaseModel):
    """A change that the root cause cites."""

    time: datetime
    entity: str
    field: str
    old: str
    new: str


class Reply(BaseModel):
    """What the standard agent answered on the same incident, in its own words."""

    names: list[str]
    explanation: str
    score: float


class Replay(BaseModel):
    incident: str
    seconds: float
    # How many rows of alerts, events, objects, logs, spans and metrics the timeline sums up.
    raw_rows: int
    # The part of the recording that is worth watching.
    start: datetime
    end: datetime
    timeline: list[Entry]
    before_list: Step
    after_list: Step
    suspects: list[JudgedSuspect]
    root_causes: list[Finding]
    # False if the model said that it is only the best lead.
    proven: bool
    # What only the investigation of a live cluster asks for.
    summary: str
    check: str
    fix: str
    # The first change or event that the root cause cites.
    began: datetime | None
    edits: list[Edit]
    nodes: list[Node]
    edges: list[Edge]
    rows: dict[str, str]
    standard_agent: list[Reply]


def build_replay(
    incident: str,
    transcript: Path,
    connection: duckdb.DuckDBPyConnection,
    baseline: Sequence[RunRecord] = (),
    suspects: Sequence[Finding] = (),
    conclusion: OpenConclusion | None = None,
) -> Replay:
    """Without given suspects and conclusion, take them as the model wrote them."""
    lines = [json.loads(line) for line in transcript.read_text("utf-8").splitlines()]
    # Earlier lists and conclusions were sent back or replaced.
    listed_at, listed = [*_calls(lines, "list_suspects")][-1]
    concluded = [OpenConclusion.model_validate(it) for _, it in _calls(lines, "name_root_causes")]
    suspects = suspects or Suspects.model_validate(listed).suspects
    conclusion = conclusion or [each for each in concluded if not each.problem][-1]
    graph = build_graph(connection)
    causes = [cause.name for cause in conclusion.root_causes]
    named = [*causes, *(suspect.name for suspect in suspects)]
    # The graph only knows entities that depend on something, or that something depends on.
    graph.add_nodes_from([name for name in named if locate(graph, name) is None])
    began = _began(connection, conclusion.root_causes)
    failing = find_failing(connection, graph, began)
    nodes = [
        Node(id=node, role=role, column=column, vitals=read_vitals(connection, node, began))
        for node, role, column in place(graph, causes, named, failing)
    ]
    shown = {node.id for node in nodes}
    origins = {node.id for node in nodes if node.role == "root cause"}
    reached = origins.union(*(nx.ancestors(graph, origin) for origin in origins))
    # The database returns ties in any order. Sorting them keeps the saved file the same.
    entries = sorted(collect_entries(connection), key=lambda entry: (entry.start, entry.ref))
    links = sorted(graph.edges(data=True), key=lambda link: link[:2])
    start, end = _period(connection, entries, began)
    cited = {ref for suspect in suspects for ref in suspect.citations}
    cited |= {ref for cause in conclusion.root_causes for ref in cause.citations}
    return Replay(
        incident=incident,
        seconds=lines[-1]["seconds"],
        raw_rows=sum(_count(connection, table) for table in RAW_TABLES),
        start=start,
        end=end,
        timeline=entries,
        before_list=_step(lines[: listed_at + 1]),
        after_list=_step(lines[listed_at + 1 :]),
        suspects=_judge(suspects, conclusion, graph),
        root_causes=conclusion.root_causes,
        proven=conclusion.proven,
        summary=conclusion.summary,
        check=conclusion.check,
        fix=conclusion.fix,
        began=began,
        edits=_edits(connection, conclusion.root_causes),
        nodes=nodes,
        edges=[
            Edge(source=source, target=target, why=data["why"], carried_failure=target in reached)
            for source, target, data in links
            if {source, target} <= shown
        ],
        rows={ref: _cut(read_citation(connection, ref) or "") for ref in sorted(cited)},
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
                # The model may have sent something else than JSON, and then tried again.
                with suppress(json.JSONDecodeError):
                    yield number, json.loads(block["arguments"])


def _judge(
    suspects: Sequence[Finding], conclusion: Conclusion, graph: Graph
) -> list[JudgedSuspect]:
    """Keep the order of the list. A suspect without a verdict had been refused by the checklist."""
    causes = {cause.name: cause for cause in conclusion.root_causes}
    verdicts: dict[str, tuple[Verdict, str]] = {
        **{other.name: (other.verdict, other.reason) for other in conclusion.dropped},
        **{name: ("root_cause", cause.claim) for name, cause in causes.items()},
    }
    # A root cause may never have been on the list.
    findings = causes | {suspect.name: suspect for suspect in suspects}
    order = dict.fromkeys([*(suspect.name for suspect in suspects), *causes])
    return [
        JudgedSuspect(
            finding=findings[name],
            node=locate(graph, name) or name,
            verdict=verdicts[name][0],
            reason=verdicts[name][1],
        )
        for name in order
        if name in verdicts
    ]


def _step(lines: Sequence[Line]) -> Step:
    return Step(
        seconds=round(lines[-1]["seconds"] - lines[0]["seconds"], 1),
        turns=sum(line["kind"] == "assistant" for line in lines),
        queries=sum(1 for _ in _calls(lines, "run_sql")),
    )


def _count(connection: duckdb.DuckDBPyConnection, table: str) -> int:
    [(count,)] = connection.execute(f"SELECT count(*) FROM {table}").fetchall()
    return int(count)


def _cut(text: str) -> str:
    return text if len(text) <= LONGEST_VALUE else f"{text[:LONGEST_VALUE]}…"


def _edits(connection: duckdb.DuckDBPyConnection, causes: Sequence[Finding]) -> list[Edit]:
    refs = [ref for cause in causes for ref in cause.citations]
    return [
        Edit(time=time, entity=entity, field=field, old=_cut(old), new=_cut(new))
        for time, entity, field, old, new in connection.execute(EDITS, {"refs": refs}).fetchall()
    ]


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


def _period(
    connection: duckdb.DuckDBPyConnection, entries: Sequence[Entry], began: datetime | None
) -> tuple[datetime, datetime]:
    """Start with the first alert, or before the fault if no alert came first."""
    [(first, last)] = connection.execute(RECORDED).fetchall()
    hints = [entry.start for entry in entries if entry.source == "alert"]
    hints += [began - CALM] if began else []
    # An alert can have been firing for days.
    start = max(first, min(hints, default=first))
    return start.replace(second=0, microsecond=0), last
