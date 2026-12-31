"""Nothing confidential is written down or sent to a model."""

from typing import Any

import pytest

from firstfault.live.privacy import hide_confidential

TEMPLATE = {
    "spec": {
        "containers": [
            {
                "name": "web",
                "args": ["--port=80", "--token=hunter2"],
                "env": [
                    {"name": "DB_PASSWORD", "value": "hunter2"},
                    {"name": "DB_URL", "value": "postgres://web:hunter2@db:5432/shop"},
                    {"name": "MODE", "value": "live"},
                ],
            }
        ]
    }
}
OBJECTS = [
    {"kind": "Deployment", "spec": {"template": TEMPLATE}},
    {"kind": "CronJob", "spec": {"jobTemplate": {"spec": {"template": TEMPLATE}}}},
    {"kind": "ConfigMap", "data": {"api-key": "hunter2", "mode": "live"}},
    {"kind": "ConfigMap", "data": {"app.yaml": "mode: live\ndb:\n  password: hunter2\n"}},
    {"kind": "ConfigMap", "data": {"app.json": '{"mode": "live", "dbPassword": "hunter2"}'}},
    {"kind": "HelmRelease", "spec": {"values": {"mode": "live", "auth": {"password": "hunter2"}}}},
    {"kind": "Pool", "spec": {"mode": "live", "users": [{"name": "a", "tokens": ["hunter2"]}]}},
]


def hide(body: dict[str, Any], **metadata: Any) -> dict[str, Any]:
    return hide_confidential(body | {"metadata": {"name": "web", **metadata}})


@pytest.mark.parametrize("body", OBJECTS, ids=lambda body: str(body["kind"]))
def test_confidential_values_are_hidden_wherever_they_are(body: dict[str, Any]) -> None:
    text = str(hide(body))

    assert "hunter2" not in text
    # The same value has the same code everywhere, so that a wrong password can still be found.
    assert "(hidden, version f52f)" in text
    assert "live" in text


OPEN = [
    "DB_PASS=hunter2",
    "ADMIN_PWD=hunter2 && ./start",
    "Server=db;Password=hunter2;Database=shop",
    "root:hunter2@tcp(db:3306)/shop",
    "password: ab,hunter2",
    "password = hunter2 and more",
    "db:\n  password: |\n    hunter2\n    hunter2\n  host: db",
    '{\\"dbPassword\\":\\"hunter2\\"}',
    '"password": "a\\"hunter2"',
    'curl --header "Authorization: Bearer hunter2" http://db',
    "mysql --password hunter2 --port 80",
    "requirepass hunter2\nport 6379",
    "CREATE USER web WITH PASSWORD 'hunter2'",
    "-----BEGIN PRIVATE KEY-----\nhunter2\n-----END PRIVATE KEY-----",
]


@pytest.mark.parametrize("text", OPEN)
def test_confidential_values_in_a_text_are_hidden(text: str) -> None:
    hidden = hide({"kind": "ConfigMap", "data": {"file": text}})

    assert "hunter2" not in str(hidden)
    assert "(hidden, version " in str(hidden)
    # What an earlier look had hidden stays the same.
    assert hide(hidden) == hidden


@pytest.mark.parametrize("value", ["12345678", "$ecret", "$2a$10$abc", "abc", ["--token", "abc"]])
def test_a_value_is_hidden_whatever_it_looks_like(value: object) -> None:
    body = {"kind": "Pod", "spec": {"env": [{"name": "DB_PASSWORD", "value": value}]}}

    assert str(value) not in str(hide(body))


HARMLESS = [
    ("GOOGLE_APPLICATION_CREDENTIALS", "/var/secrets/key.json"),
    ("TOKEN_SERVICE_ADDR", "token:8080"),
    ("ACCESS_TOKEN_LIFETIME", "15m"),
    ("MAX_TOKENS", "1000000"),
    ("DB_PASSWORD", ""),
    ("DB_PASSWORD", "$(OTHER)"),
    ("BYPASS_PROXY", "10.0.0.0/8"),
    ("COMMAND", "serve --authorization-mode=Node,RBAC --use-token --port 80"),
    ("CONFIG", "location / { proxy_pass http://cart:8080; }"),
    ("MESSAGE", 'secret "web-tls" not found, and the password is wrong'),
    ("IMAGE", "shop/web:1.2@sha256:abc"),
]


@pytest.mark.parametrize(("name", "value"), HARMLESS)
def test_what_can_explain_an_outage_stays_readable(name: str, value: str) -> None:
    body = {"kind": "Pod", "spec": {"env": [{"name": name, "value": value}]}}

    assert hide(body)["spec"] == body["spec"]


def test_what_only_points_to_a_secret_stays_readable() -> None:
    source = {"secretKeyRef": {"name": "db", "key": "password"}}
    body = {
        "kind": "Pod",
        "spec": {
            "containers": [{"name": "web", "env": [{"name": "DB_PASSWORD", "valueFrom": source}]}],
            "volumes": [{"name": "tls", "secret": {"secretName": "web-tls"}}],
            "imagePullSecrets": [{"name": "registry"}],
        },
        "data": {"app.yaml": "secretName: web-tls\npasswordFile: /run/pw\nurl: http://db:5432\n"},
    }
    note = {"nginx.ingress.kubernetes.io/auth-secret": "basic-auth"}

    assert hide(body, annotations=note) == body | {"metadata": {"name": "web", "annotations": note}}
