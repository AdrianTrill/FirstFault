"""Writes the result of an investigation for people to read in a terminal."""

from collections.abc import Iterable
from textwrap import wrap

import duckdb

from firstfault.agent.checklist import OpenConclusion
from firstfault.agent.evidence import CITATION
from firstfault.agent.investigation import Result

WIDTH = 100
LONGEST_ROW = 240

# How to say what a cited row shows. Every table has its own way.
SENTENCES = {
    "alerts": "strftime(started, '%H:%M:%S') || ' alert ' || name || ': ' || description",
    "changes": """strftime(time, '%H:%M:%S') || ' ' || coalesce(nullif(namespace, ''), 'cluster')
        || '/' || kind || '/' || name || ' ' || action || ' '
        || CASE action WHEN 'updated' THEN field || ': ' || old_value || ' -> ' || new_value
            ELSE '' END""",
    "events": """strftime(time, '%H:%M:%S') || ' ' || kind || '/' || name || ' ' || reason || ': '
        || message""",
    "logs": "strftime(time, '%H:%M:%S') || ' ' || service || ' logged: ' || body",
    "metrics": """strftime(time, '%H:%M:%S') || ' ' || metric || ' of '
        || coalesce(nullif(pod, ''), service) || ' = ' || value""",
    "objects": """coalesce(nullif(namespace, ''), 'cluster') || '/' || kind || '/' || name
        || ' as it was at ' || strftime(seen_at, '%H:%M:%S')""",
    "service_health": """strftime(time, '%H:%M') || ' ' || service || ': ' || calls || ' calls, '
        || errors || ' errors' || coalesce(', p95 ' || p95_ms || ' ms', '')""",
    "spans": """strftime(time, '%H:%M:%S') || ' ' || service || ' ' || name || ': ' || status
        || ' after ' || round(duration_ms) || ' ms ' || status_message""",
}


def write_report(connection: duckdb.DuckDBPyConnection, result: Result, problem: str) -> str:
    conclusion = result.conclusion
    instead = conclusion.instead if isinstance(conclusion, OpenConclusion) else ""
    named = conclusion.not_found if isinstance(conclusion, OpenConclusion) else []
    if not result.root_causes and not instead:
        return "No suspect found. Try a longer period with --minutes."
    lines = []
    if unknown := [name for name in named if name in problem and not _exists(connection, name)]:
        note = f"There is no {' or '.join(unknown)} in this cluster. This is what comes closest."
        lines += [*_paragraph(note, ""), ""]
    if result.root_causes:
        proven = conclusion is not None and conclusion.proven
        lines.append("ROOT CAUSE" if proven else "BEST LEAD, not proven by the evidence")
    else:
        lines += ["NOTHING IN THIS CLUSTER IS TO BLAME", "", *_paragraph(instead, "  ")]
        lines += _evidence(connection, [match.group() for match in CITATION.finditer(instead)])
    for cause in result.root_causes:
        lines += ["", f"  {cause.name}", *_paragraph(cause.claim, "    ")]
        lines += _evidence(connection, cause.citations)
    dropped = result.conclusion.dropped if result.conclusion else []
    if dropped:
        lines += ["", "NOT THE CAUSE"]
        for other in dropped:
            lines += ["", f"  {other.name} ({other.verdict})", *_paragraph(other.reason, "    ")]
    return "\n".join([*lines, "", "All times are in UTC."])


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
