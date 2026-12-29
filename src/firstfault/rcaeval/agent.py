"""Runs FirstFault on an RCAEval case, with the same tools and checklist as on a cluster."""

import json
from datetime import datetime
from pathlib import Path

import duckdb

from firstfault.agent.answers import MAX_SUSPECTS
from firstfault.agent.checklist import Checklist
from firstfault.agent.graph import Graph, build_graph
from firstfault.agent.investigation import Case, Result, tick_off
from firstfault.data.download import Incident
from firstfault.model import Conversations
from firstfault.rcaeval.cases import read_info
from firstfault.rcaeval.load import load_case
from firstfault.rcaeval.timeline import collect_facts
from firstfault.runs import Outcome
from firstfault.sandbox.database import open_locked
from firstfault.transcript import Transcript

PROMPTS = {
    path.stem: path.read_text("utf-8") for path in Path(__file__).parent.glob("prompts/*.txt")
}
# Some services record no calls of their own. Their callers name them, as in app.CartService/Get.
SILENT_CALLS = r"""
    SELECT service, lower(regexp_extract(name, '(\w+)/\w+$', 1)) AS callee, count(*),
        avg((status = 'Error')::INT)
    FROM spans WHERE callee IN (SELECT service FROM metrics)
        AND callee NOT IN (SELECT service FROM spans) GROUP BY ALL
"""


async def investigate(incident: Incident, client: Conversations, transcript: Transcript) -> Outcome:
    info = read_info(incident.snapshot)
    services = info.candidate_services
    with open_locked(load_case(incident.snapshot, incident.databases)) as connection:
        case = Case(
            connection=connection,
            graph=service_graph(connection),
            briefing=PROMPTS["briefing"].format(
                system=info.system,
                fault=f"{info.fault:%H:%M:%S}",
                services=", ".join(services),
                example=services[0],
                entries=_timeline(connection, info.fault),
            ),
            client=client,
            transcript=transcript,
            tools=PROMPTS["tools"].format(example=services[0]),
        )
        checklist = Checklist(connection, case.shown, candidates=frozenset(services))
        task = PROMPTS["checklist"].format(limit=MAX_SUSPECTS)
        result = await tick_off(case, task, checklist)
    ranks = rank(result)
    return Outcome(answer=json.dumps({"ranks": ranks}) if ranks else None, finished=result.finished)


def service_graph(connection: duckdb.DuckDBPyConnection) -> Graph:
    graph = build_graph(connection)
    for caller, callee, calls, errors in connection.execute(SILENT_CALLS).fetchall():
        why = f"calls it ({calls} times in the traces, {errors:.0%} errors)"
        graph.add_edge(f"service/{caller}", f"service/{callee}", why=why)
    return graph


def rank(result: Result) -> list[str]:
    """Put the root cause first, then the other suspects in the order they were listed."""
    names = [finding.name for finding in (*result.root_causes, *result.suspects)]
    return list(dict.fromkeys(name.rsplit("/", 1)[-1] for name in names))


def _timeline(connection: duckdb.DuckDBPyConnection, fault: datetime) -> str:
    facts = collect_facts(connection, fault)
    lines = [f"{fact.start:%H:%M:%S} [{fact.ref}] {fact.source}: {fact.text}" for fact in facts]
    return "\n".join(line if len(line) <= 400 else f"{line[:400]}..." for line in lines)
