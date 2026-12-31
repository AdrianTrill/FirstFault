"""What probes and applications report through Prometheus."""

import json

import duckdb

from firstfault.agent.numbers import MOST_NUMBERS, find_unreachable, list_numbers


def test_services_that_fail_a_probe_and_numbers_that_changed_are_listed() -> None:
    values: dict[tuple[str, str], list[float]] = {
        ("probe_success", "cart.shop:80"): [1, 1, 0],
        ("probe_success", "http://bank.shop.svc/up"): [0, 0, 0],
        ("probe_success", "web.shop:80"): [0, 1, 1],
        ("probe_success", "gone.shop:80"): [0, 0, 0],
        ("requests_total", "a"): [100, 150, 200],
        ("requests_total", "b"): [100, 100, 300],
        ("queue_depth", "a"): [0, 90, 200],
        ("queue_capacity", "a"): [256, 256, 256],
        ("container_memory_working_set_bytes", "a"): [1, 2, 3],
        ("build_info", "a"): [0, 1, 1],
    }
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE metrics (row_id INT, metric TEXT, tags JSON, time TIMESTAMP, value DOUBLE);
            CREATE TABLE objects (row_id INT, seen_at INT, kind TEXT, namespace TEXT, name TEXT,
                body TEXT);
            INSERT INTO objects SELECT 1, 1, 'Service', 'shop', name, '{}'
                FROM (VALUES ('bank'), ('cart'), ('web')) AS services(name)
        """)
        for number, ((metric, instance), samples) in enumerate(values.items()):
            for minute, value in enumerate(samples):
                row = [10 * number + minute, metric, json.dumps({"instance": instance}), value]
                connection.execute(
                    f"INSERT INTO metrics VALUES (?, ?, ?, '2025-01-01 12:0{minute}', ?)", row
                )

        assert [(each.entity, each.ref, each.text) for each in find_unreachable(connection)] == [
            (
                "shop/Service/cart",
                "metrics:2",
                "doesn't answer the probe of cart.shop:80, and last did at 12:01",
            ),
            (
                "shop/Service/bank",
                "metrics:12",
                "doesn't answer the probe of http://bank.shop.svc/up, and never did in this time",
            ),
        ]
        assert list_numbers(connection) == [
            "[metrics:62] 12:00 to 12:02: queue_depth from 0 to 200",
            "[metrics:52] 12:00 to 12:02: requests_total from 200 to 500, in 2 series together",
        ]
        for number in range(MOST_NUMBERS):
            connection.execute(f"""INSERT INTO metrics
                SELECT row_id, 'other_{number}', tags, time, value FROM metrics
                WHERE metric = 'queue_depth'""")
        assert list_numbers(connection)[-1] == "... and 2 more metrics have changed"
