"""Chooses which entities the replay shows, and where they stand in its graph."""

import re
from datetime import datetime
from typing import Literal

import duckdb
import networkx as nx

from firstfault.agent.graph import Graph
from firstfault.agent.toolbox import find_node
from firstfault.report.vitals import logged_errors_jumped

FAILING = """
    SELECT DISTINCT subject FROM alerts WHERE severity <> 'none' AND subject <> ''
    UNION SELECT service FROM service_health
        GROUP BY service HAVING sum(errors) >= 0.05 * sum(calls) OR max(error_share) >= 0.2
"""

# More would not fit on a screen. The entities closest to the root cause come first.
MOST_NODES = 9
# What comes after the name of the workload in the name of a pod.
POD_SUFFIX = re.compile(r"(-[a-z0-9]{6,10})?-[a-z0-9]{5}$|-\d+$")

type Role = Literal["root cause", "suspect", "failing", "between"]


def locate(graph: Graph, entity: str) -> str | None:
    """Find an entity in the graph. It has no pods, so a pod counts as what it belongs to."""
    if node := find_node(graph, entity):
        return node
    is_pod = "/Pod/" in entity or "/" not in entity
    return find_node(graph, POD_SUFFIX.sub("", entity)) if is_pod else None


def find_failing(
    connection: duckdb.DuckDBPyConnection, graph: Graph, began: datetime | None
) -> set[str]:
    """Find the entities that alerts or error rates point at. Without metrics, the logs have to."""
    names = [name for (name,) in connection.execute(FAILING).fetchall()]
    [(has_metrics,)] = connection.execute("SELECT count(*) > 0 FROM service_health").fetchall()
    if not has_metrics:
        services = connection.execute("SELECT DISTINCT service FROM logs").fetchall()
        names += [name for (name,) in services if logged_errors_jumped(connection, name, began)]
    return {node for name in names if (node := locate(graph, name))}


def place(
    graph: Graph, causes: list[str], suspects: list[str], failing: set[str]
) -> list[tuple[str, Role, int]]:
    """Keep the suspects, and the way from the root cause to the failing services."""
    targets = {node for name in causes if (node := locate(graph, name))}
    others = {node for name in suspects if (node := locate(graph, name))} - targets
    kept = targets | others
    ways: list[list[str]] = [
        nx.shortest_path(graph, source, target)
        for source in sorted(failing)
        for target in sorted(targets)
        if nx.has_path(graph, source, target)
    ]
    for way in sorted(ways, key=len):
        if len(kept | set(way)) <= MOST_NODES:
            kept |= set(way)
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
