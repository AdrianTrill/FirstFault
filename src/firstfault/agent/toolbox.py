"""The tools of the benchmarks' model: SQL on one incident and its dependency graph."""

import asyncio
from difflib import get_close_matches
from typing import Annotated, Any

import duckdb
from pydantic import AliasChoices, BaseModel, Field
from stirrup.core.models import Tool, ToolResult

from firstfault.agent.evidence import shown_by
from firstfault.agent.graph import Graph

MAX_ROWS = 50
MAX_CELL = 400
# A few large values, such as one whole object, may be longer.
MAX_CHARACTERS = 16_000
SQL_SECONDS = 30


class SqlInput(BaseModel):
    """A question for the incident's database."""

    # The model sometimes sends its statement under another name.
    sql: Annotated[
        str,
        Field(
            description="One DuckDB SELECT statement.",
            validation_alias=AliasChoices("sql", "command", "query"),
        ),
    ]


class SqlOutput(BaseModel):
    columns: list[str]
    rows: list[list[str]]
    more_rows: bool

    def render(self) -> str:
        if not self.rows:
            return "No rows."
        lines = [" | ".join(self.columns), *(" | ".join(row) for row in self.rows)]
        if self.more_rows:
            lines.append(f"... only the first {MAX_ROWS} rows are shown. Aggregate or filter.")
        return "\n".join(lines)


class DependencyInput(BaseModel):
    """An entity to look up in the dependency graph."""

    entity: Annotated[str, Field(description="As namespace/Kind/name, or just its name.")]


class DependencyOutput(BaseModel):
    entity: str
    depends_on: list[str]
    needed_by: list[str]

    def render(self) -> str:
        return "\n".join(
            [
                f"{self.entity} depends on:",
                *(f"  {line}" for line in self.depends_on or ["nothing known"]),
                f"{self.entity} is needed by:",
                *(f"  {line}" for line in self.needed_by or ["nothing known"]),
            ]
        )


def make_tools(
    connection: duckdb.DuckDBPyConnection, graph: Graph, shown: set[str]
) -> list[Tool[Any, None]]:
    """The tools add every row that they show to `shown`, so that only these can be cited."""
    return [sql_tool(connection, shown), dependencies_tool(graph)]


def sql_tool(connection: duckdb.DuckDBPyConnection, shown: set[str]) -> Tool[SqlInput, None]:
    async def run_sql(params: SqlInput) -> ToolResult[None]:
        try:
            output = await _query(connection, params.sql)
        except duckdb.Error as error:
            return ToolResult(content=f"SQL error: {error}", success=False)
        shown.update(shown_by(params.sql, output.rows))
        return ToolResult(content=output.render())

    return Tool[SqlInput, None](
        name="run_sql",
        description=f"Query the incident's database. Returns at most {MAX_ROWS} rows.",
        parameters=SqlInput,
        executor=run_sql,
    )


def dependencies_tool(graph: Graph) -> Tool[DependencyInput, None]:
    def show_dependencies(params: DependencyInput) -> ToolResult[None]:
        node = find_node(graph, params.entity)
        if node is None:
            close = get_close_matches(params.entity, list(graph), n=5, cutoff=0.3)
            return ToolResult(content=f"Not in the graph. Similar: {close}", success=False)
        return ToolResult(content=neighbours(graph, node).render())

    return Tool[DependencyInput, None](
        name="show_dependencies",
        description="Show what an entity depends on and what needs it: calls, config, storage, "
        "policies, nodes and custom resources.",
        parameters=DependencyInput,
        executor=show_dependencies,
    )


async def _query(connection: duckdb.DuckDBPyConnection, sql: str) -> SqlOutput:
    cursor = connection.cursor()

    def fetch() -> SqlOutput:
        cursor.execute(sql)
        rows = cursor.fetchmany(MAX_ROWS + 1)
        columns = [column[0] for column in cursor.description or []]
        room = MAX_CHARACTERS // max(len(rows) * len(columns), 1)
        return SqlOutput(
            columns=columns,
            rows=[[_cell(value, max(room, MAX_CELL)) for value in row] for row in rows[:MAX_ROWS]],
            more_rows=len(rows) > MAX_ROWS,
        )

    timer = asyncio.get_running_loop().call_later(SQL_SECONDS, cursor.interrupt)
    try:
        return await asyncio.to_thread(fetch)
    finally:
        timer.cancel()
        cursor.close()


def _cell(value: object, length: int) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= length else f"{text[:length]}... ({len(text)} characters)"


def neighbours(graph: Graph, node: str) -> DependencyOutput:
    return DependencyOutput(
        entity=node,
        depends_on=[f"{to}: {data['why']}" for _, to, data in graph.out_edges(node, data=True)],
        needed_by=[f"{who}: {data['why']}" for who, _, data in graph.in_edges(node, data=True)],
    )


def find_node(graph: Graph, entity: str) -> str | None:
    """Accept a full id, or a bare name if it belongs to a single workload or object."""
    if entity in graph:
        return entity
    named: list[str] = [
        node for node in graph if node.rsplit("/", 1)[1] == entity.rsplit("/", 1)[-1]
    ]
    workloads = [node for node in named if "/Service/" not in node]
    return next(iter(workloads or named), None)
