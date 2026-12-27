"""Finds the incidents that FirstFault's rule about edits speaks to, without looking at answers.

The rule was written after seeing the development answers, so results are also shown apart for
the incidents where it applies and for all others.
"""

from collections.abc import Iterable

import duckdb

from firstfault.data.download import DataFolder
from firstfault.data.load import load_incident
from firstfault.sandbox.database import open_locked

RULE_APPLIES = """
    SELECT count(*) > 0 FROM changes edit JOIN changes restart
        ON abs(epoch(edit.time) - epoch(restart.time)) <= 60
    WHERE restart.field LIKE '%restartedAt'
        AND edit.action = 'updated' AND edit.field NOT LIKE '%restartedAt'
        AND (edit.kind, edit.namespace, edit.name)
            <> (restart.kind, restart.namespace, restart.name)
"""


def rule_applies(connection: duckdb.DuckDBPyConnection) -> bool:
    """True if a setting was edited within a minute of another object's restart."""
    row = connection.execute(RULE_APPLIES).fetchone()
    return bool(row and row[0])


def incidents_with_rule(incidents: Iterable[str], data: DataFolder) -> set[str]:
    found = set()
    for name in incidents:
        incident = data.incident(name)
        with open_locked(load_incident(incident.snapshot, incident.databases)) as connection:
            if rule_applies(connection):
                found.add(name)
    return found
