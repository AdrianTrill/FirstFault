"""Citations: every claim points to rows that exist and that name the entity."""

import re

import duckdb

TABLES = ("alerts", "changes", "events", "logs", "metrics", "objects", "service_health", "spans")
CITATION = re.compile(rf"({'|'.join(TABLES)}):(\d+)")
ENTITY = re.compile(r"[^/\s]+/[A-Z][A-Za-z]+/[^/\s]+")
SHOWN = 300


def read_citation(connection: duckdb.DuckDBPyConnection, citation: str) -> str | None:
    """Return the cited row as text, or None if there is no such row."""
    match = CITATION.fullmatch(citation.strip())
    if not match:
        return None
    table, row_id = match.groups()
    cursor = connection.cursor().execute(f"SELECT * FROM {table} WHERE row_id = ?", [int(row_id)])
    names = [column[0] for column in cursor.description or []]
    row = cursor.fetchone()
    if row is None:
        return None
    return " ".join(f"{name}={value}" for name, value in zip(names, row, strict=True))


def problems(connection: duckdb.DuckDBPyConnection, name: str, citations: list[str]) -> list[str]:
    """Say what is wrong with a named entity and its citations, so that the model can fix it."""
    if not ENTITY.fullmatch(name):
        return [f"{name!r} is not in the form namespace/Kind/name"]
    if not citations:
        return [f"{name}: cites no rows. Add at least one as table:row_id"]
    rows = {citation: read_citation(connection, citation) for citation in citations}
    missing = [citation for citation, row in rows.items() if row is None]
    if missing:
        return [f"{name}: no such rows: {', '.join(missing)}. Cite rows as table:row_id"]
    entity = name.rsplit("/", 1)[1]
    if not any(entity in row for row in rows.values() if row):
        return [f"{name}: none of the cited rows mentions {entity!r}. Cite one that does"]
    return []


def quote(connection: duckdb.DuckDBPyConnection, citations: list[str]) -> str:
    """Write the cited rows out, as the evidence of the final answer."""
    rows = [(citation, read_citation(connection, citation)) for citation in citations]
    return " | ".join(f"[{citation}] {(row or '')[:SHOWN]}" for citation, row in rows)
