"""Calls that a service makes again because they failed, as the traces show them."""

import duckdb
import pytest

from firstfault.agent.repeats import find_repeats


@pytest.mark.parametrize(
    ("statuses", "found"),
    [
        (["Error", "Error", "Ok"], ["repeats failed calls of Charge: 3.0 calls for each request"]),
        # A shop also asks for the price of three things.
        (["Ok", "Ok", "Ok"], []),
        (["Ok", "Ok", "Error"], []),
    ],
)
def test_only_calls_after_a_failure_are_repeats(statuses: list[str], found: list[str]) -> None:
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE objects (row_id INT, seen_at INT, kind TEXT, namespace TEXT, name TEXT,
                body TEXT);
            CREATE TABLE spans (row_id INT, time INT, trace_id TEXT, parent_span_id TEXT,
                service TEXT, name TEXT, status TEXT);
            INSERT INTO objects VALUES (1, 1, 'Deployment', 'shop', 'checkout', '{}')""")
        for request in range(6):
            for number, status in enumerate(statuses):
                row = [10 * request + number, number, f"t{request}", "s1", status]
                connection.execute(
                    "INSERT INTO spans VALUES (?, ?, ?, ?, 'checkout', 'Charge', ?)", row
                )

        repeats = [*find_repeats(connection)]

    assert [each.text for each in repeats] == found
    assert all(each.entity == "shop/Deployment/checkout" for each in repeats)
