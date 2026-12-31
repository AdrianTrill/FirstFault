"""Citations: every claim points to rows that exist, that name the entity and that were read."""

import re

import duckdb

TABLES = (
    *("alerts", "changes", "container_usage", "events", "logs", "metrics", "objects"),
    *("service_health", "spans"),
)
CITATION = re.compile(rf"({'|'.join(TABLES)}):(\d+)")
# Queries rename and combine row numbers, so they can be in any column, alone or as a list.
NUMBERS = re.compile(r"\[?\d+(?:, ?\d+)*\]?")
# A kind can hold digits, and the group that it belongs to, such as Service.serving.knative.dev.
ENTITY = re.compile(r"[^/\s]+/[A-Z][A-Za-z0-9.-]*/[^/\s]+")
SHOWN = 300


def cited_in(text: str) -> set[str]:
    return {match.group() for match in CITATION.finditer(text)}


def shown_by(sql: str, rows: list[list[str]]) -> set[str]:
    """The rows that the result of a query may have shown to the model."""
    tables = [table for table in TABLES if re.search(rf"\b{table}\b", sql)]
    lists = [cell for row in rows for cell in row if NUMBERS.fullmatch(cell)]
    numbers = {number for cell in lists for number in re.findall(r"\d+", cell)}
    return {f"{table}:{number}" for table in tables for number in numbers}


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
    if any(citation.startswith("log_patterns:") for citation in missing):
        return [f"{name}: log_patterns only sums logs up. Read its example and cite logs:row_id"]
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
