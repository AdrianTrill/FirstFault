"""Says what probes and applications report, such as an address without an answer, or a queue."""

import re
from collections.abc import Iterator

import duckdb

from firstfault.agent.condition import LATEST, Trouble

PROBES = """
    SELECT tags ->> 'instance' AS address, arg_max(row_id, time), max(time) FILTER (value > 0)
    FROM metrics WHERE metric = 'probe_success'
    GROUP BY address HAVING arg_max(value, time) = 0 ORDER BY address
"""
# The name and the namespace of a service, such as in http://web.shop.svc:80/health.
ADDRESS = re.compile(r"(?:\w+://)?([\w-]+)\.([\w-]+)[.:/]")
MOST_NUMBERS = 12
# What containers use and how services answer has tables of its own.
OTHERS = "^(container_|kube_|traces_span_metrics_|probe_)|_info$"
CHANGED = f"""
    WITH series AS (
        SELECT metric, tags, arg_min(value, time) AS first, arg_max(value, time) AS last,
            min(time) AS since, max(time) AS until, arg_max(row_id, time) AS row_id
        FROM metrics WHERE NOT regexp_matches(metric, '{OTHERS}') AND isfinite(value)
        GROUP BY metric, tags
    )
    SELECT metric, sum(first) AS before, sum(last) AS after, min(since), max(until),
        arg_max(row_id, abs(last - first)), count(*)
    FROM series GROUP BY metric HAVING before <> after
    ORDER BY abs(after - before) / greatest(abs(before), 1) DESC, metric
"""


def find_unreachable(connection: duckdb.DuckDBPyConnection) -> Iterator[Trouble]:
    """List the services that a probe can't reach. It may be told to watch others that are gone."""
    known = {tuple(row[:3]) for row in connection.execute(LATEST).fetchall()}
    for address, row_id, worked in connection.execute(PROBES).fetchall():
        match = ADDRESS.match(address)
        if match and ("Service", match[2], match[1]) in known:
            before = f"last did at {worked:%H:%M}" if worked else "never did in this time"
            yield Trouble(
                entity=f"{match[2]}/Service/{match[1]}",
                owner=None,
                ref=f"metrics:{row_id}",
                text=f"doesn't answer the probe of {address}, and {before}",
            )


def list_numbers(connection: duckdb.DuckDBPyConnection) -> list[str]:
    """List the metrics that changed most, one in each line."""
    changed = [
        f"[metrics:{row_id}] {since:%H:%M} to {until:%H:%M}: {metric} from {before:,.6g} to "
        f"{after:,.6g}" + (f", in {series} series together" if series > 1 else "")
        for metric, before, after, since, until, row_id, series in connection.execute(
            CHANGED
        ).fetchall()
    ]
    more = len(changed) - MOST_NUMBERS
    return changed[:MOST_NUMBERS] + [f"... and {more} more metrics have changed"] * (more > 0)
