"""Writes the result of an investigation for people to read in a terminal."""

from collections.abc import Iterable
from textwrap import wrap

import duckdb

from firstfault.agent.checklist import OpenConclusion
from firstfault.agent.evidence import CITATION
from firstfault.agent.investigation import Result
from firstfault.live.collect import Gaps

WIDTH = 100
LONGEST_ROW = 240


def _at(column: str) -> str:
    """SQL for the time of a row, with its day if that isn't today."""
    today = "(SELECT max(seen_at)::DATE FROM objects)"
    day = f"CASE WHEN {column}::DATE = {today} THEN '' ELSE strftime({column}, '%Y-%m-%d ') END"
    return f"{day} || strftime({column}, '%H:%M:%S')"


# How to say what a cited row shows. Every table has its own way.
SENTENCES = {
    "alerts": f"{_at('started')} || ' alert ' || name || ': ' || description",
    "changes": f"""{_at("time")} || ' ' || coalesce(nullif(namespace, ''), 'cluster')
        || '/' || kind || '/' || name || ' ' || CASE
            WHEN action = 'updated' AND field = '' THEN new_value
            WHEN action = 'updated'
                THEN 'updated ' || field || ': ' || old_value || ' -> ' || new_value
            WHEN action = 'deleted' THEN 'deleted, ' || old_value ELSE action END""",
    "container_usage": f"""{_at("time")} || ' ' || pod || ' ' || container || ' used '
        || coalesce(cpu_millicores || 'm CPU, ', '') || coalesce(memory_mib || ' MiB memory', '')
        || coalesce(', throttled in ' || round(100 * throttled_share) || '% of the time', '')""",
    "events": f"""{_at("time")} || ' ' || kind || '/' || name || ' ' || reason || ': '
        || message""",
    "logs": f"{_at('time')} || ' ' || service || ' logged: ' || body",
    "metrics": f"""{_at("time")} || ' ' || metric || ' of '
        || coalesce(nullif(pod, ''), service) || ' = ' || value""",
    "objects": """coalesce(nullif(namespace, ''), 'cluster') || '/' || kind || '/' || name
        || ' as it was at ' || strftime(seen_at, '%H:%M:%S')""",
    "service_health": """strftime(time, '%H:%M') || ' ' || service || ': ' || calls || ' calls, '
        || errors || ' errors' || coalesce(', p95 ' || p95_ms || ' ms', '')""",
    "spans": f"""{_at("time")} || ' ' || service || ' ' || name || ': ' || status
        || ' after ' || round(duration_ms) || ' ms ' || status_message""",
}


def write_report(
    connection: duckdb.DuckDBPyConnection, result: Result, problem: str, gaps: Gaps
) -> str:
    conclusion = result.conclusion if isinstance(result.conclusion, OpenConclusion) else None
    instead = conclusion.instead if conclusion else ""
    named = conclusion.not_found if conclusion else []
    if not result.root_causes and not instead:
        return "No suspect found. Try a longer period with --minutes."
    lines = []
    if unknown := [name for name in named if name in problem and not _exists(connection, name)]:
        note = f"There is no {' or '.join(unknown)} in this cluster. This is what comes closest."
        lines += [*_paragraph(note, ""), ""]
    if result.root_causes:
        if conclusion and conclusion.summary:
            lines += ["IN SHORT", "", *_paragraph(conclusion.summary, "  "), ""]
        proven = conclusion is not None and conclusion.proven
        lines.append("ROOT CAUSE" if proven else "BEST LEAD, not proven by the evidence")
    else:
        lines += ["NO FAULT FOUND IN THIS CLUSTER", "", *_paragraph(instead, "  ")]
        lines += _evidence(connection, [match.group() for match in CITATION.finditer(instead)])
    for cause in result.root_causes:
        lines += ["", f"  {cause.name}", *_paragraph(cause.claim, "    ")]
        lines += _evidence(connection, cause.citations)
    if conclusion and conclusion.check and not conclusion.proven:
        lines += ["", "HOW TO MAKE SURE", "", *_paragraph(conclusion.check, "  ")]
    if conclusion and conclusion.fix:
        lines += ["", "POSSIBLE FIX, not tried", "", *_paragraph(conclusion.fix, "  ")]
    dropped = result.conclusion.dropped if result.conclusion else []
    if dropped:
        lines += ["", "NOT THE CAUSE"]
        for other in dropped:
            lines += ["", f"  {other.name} ({other.verdict})", *_paragraph(other.reason, "    ")]
    return "\n".join([*lines, "", *_paragraph(_scope(connection, gaps), "")])


def _scope(connection: duckdb.DuckDBPyConnection, gaps: Gaps) -> str:
    """Say what the answer rests on, because what was not read can't be in it."""
    query = """
        SELECT (SELECT count(*) FROM objects), (SELECT count(*) FROM events), count(*),
            strftime(min(time), '%H:%M:%S'), strftime(max(time), '%H:%M:%S')
        FROM logs"""
    [(objects, events, lines, first, last)] = connection.execute(query).fetchall()
    text = f"Read: {objects:,} objects, {events:,} events and {lines:,} log lines"
    if lines:
        text += f", from {first} to {last}"
    if gaps.logs:
        text += f". The beginning is missing for the log of {', '.join(gaps.logs)}"
    if unread := sum(len(pods) for pods in gaps.unread.values()):
        text += f". The logs of {unread} running pods could not be read"
    return f"{text}. All times are in UTC."


def _exists(connection: duckdb.DuckDBPyConnection, name: str) -> bool:
    """Whether an object, one of its pods or a namespace has this name."""
    row = connection.execute(
        "SELECT 1 FROM objects WHERE $1 IN (name, namespace) OR starts_with(name, $1 || '-')",
        [name],
    ).fetchone()
    return row is not None


def _evidence(connection: duckdb.DuckDBPyConnection, citations: Iterable[str]) -> list[str]:
    lines = ["", "  Evidence"]
    for citation in dict.fromkeys(citations):
        lines += _paragraph(f"[{citation}] {describe(connection, citation)}", "    ")
    return lines


def describe(connection: duckdb.DuckDBPyConnection, citation: str) -> str:
    """Say in one line what a cited row shows."""
    match = CITATION.fullmatch(citation.strip())
    if not match:
        return ""
    table, row_id = match.groups()
    row = connection.execute(
        f"SELECT {SENTENCES[table]} FROM {table} WHERE row_id = ?", [int(row_id)]
    ).fetchone()
    text = " ".join(str(row[0]).split()) if row else ""
    return text if len(text) <= LONGEST_ROW else f"{text[:LONGEST_ROW]}..."


def _paragraph(text: str, indent: str) -> list[str]:
    return wrap(text, WIDTH, initial_indent=indent, subsequent_indent=indent)
