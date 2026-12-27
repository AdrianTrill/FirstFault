import duckdb
import pytest

from firstfault.report.edits import rule_applies

EDIT = ("10:00:00", "updated", "ConfigMap", "flags", "data.mode")
RESTART = "spec.template.metadata.annotations.kubectl.kubernetes.io/restartedAt"


@pytest.mark.parametrize(
    ("other", "expected"),
    [
        pytest.param(("10:00:45", "updated", "Deployment", "web", RESTART), True, id="together"),
        pytest.param(("10:01:15", "updated", "Deployment", "web", RESTART), False, id="too late"),
        pytest.param(("10:00:00", "updated", "ConfigMap", "flags", RESTART), False, id="same one"),
        pytest.param(("10:00:45", "updated", "Deployment", "web", "spec.replicas"), False, id="no"),
        pytest.param(("10:00:45", "created", "Deployment", "web", ""), False, id="new object"),
    ],
)
def test_rule_applies_to_an_edit_with_a_restart_of_something_else(
    other: tuple[str, ...], expected: bool
) -> None:
    with duckdb.connect() as connection:
        connection.execute(
            "CREATE TABLE changes (time TIMESTAMP, action TEXT, kind TEXT, namespace TEXT, "
            "name TEXT, field TEXT)"
        )
        for time, action, kind, name, field in (EDIT, other):
            row = [f"2025-01-01 {time}", action, kind, "shop", name, field]
            connection.execute("INSERT INTO changes VALUES (?, ?, ?, ?, ?, ?)", row)

        assert rule_applies(connection) is expected
