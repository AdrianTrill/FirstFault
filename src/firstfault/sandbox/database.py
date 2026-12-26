"""A DuckDB connection that can query one incident's database and reach nothing else."""

from pathlib import Path

import duckdb


def open_locked(database: Path) -> duckdb.DuckDBPyConnection:
    """Open for SQL written by a model.

    Read-only is not enough: SQL could still read any file on this machine, and even variables
    of the calling Python code.
    """
    return duckdb.connect(
        str(database),
        read_only=True,
        config={"enable_external_access": "false", "lock_configuration": "true"},
    )
