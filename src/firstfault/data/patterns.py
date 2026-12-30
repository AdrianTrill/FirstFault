"""Groups log lines that differ only in numbers and ids, so that one odd line stands out."""

import duckdb

LONGEST = 600
# Anything with a digit in it: a number, a time, an id or the name of a pod.
VARIABLE = r"\w*\d\w*"
# The one number that says what kind of line it is.
STATUS = r"(?i)(?:status(?:_?code)?|code|HTTP/[\d.]+)\W{1,4}([1-5]\d\d)\b"


def add_log_patterns(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(f"""
        CREATE TABLE log_patterns AS
        SELECT row_number() OVER (ORDER BY namespace, service, lines, first) AS row_id, *
        FROM (
            SELECT namespace, service, severity,
                try_cast(regexp_extract(body, '{STATUS}', 1) AS INTEGER) AS status,
                regexp_replace(left(body, {LONGEST}), '{VARIABLE}', '#', 'g') AS pattern,
                count(*) AS lines, min(time) AS first, max(time) AS last,
                min_by(row_id, time) AS example
            FROM logs GROUP BY ALL
        )""")
