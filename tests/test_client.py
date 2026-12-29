"""The client for people's own models, against stand-ins for servers that refuse things."""

import json
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import Any

import pytest
from stirrup.core.exceptions import ContextOverflowError
from stirrup.core.models import UserMessage

from firstfault.live.client import ModelError, OwnModel
from firstfault.settings import ModelSettings

pytestmark = pytest.mark.anyio

REPLY = {
    "id": "1",
    "object": "chat.completion",
    "created": 1,
    "model": "fake",
    "choices": [
        {
            "index": 0,
            "finish_reason": "stop",
            "message": {"role": "assistant", "content": "Ready."},
        }
    ],
}
NO_EFFORT = "Unrecognized request argument supplied: reasoning_effort"
NO_MAX = "'reasoning_effort' does not support 'max' with this model."
TOO_MANY = "max_tokens is too large: 64000. This model supports at most 16384 completion tokens."


class Server(BaseHTTPRequestHandler):
    """Refuses every request that holds one of the given settings, and answers all others."""

    refuses: dict[str, tuple[int, str]]
    asked: list[dict[str, Any]]

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.asked.append(body)
        text = json.dumps(body)
        problem = next((found for part, found in self.refuses.items() if part in text), None)
        status, message = problem or (200, "")
        reply = {"error": {"message": message}} if problem else REPLY
        page = b"<!doctype html>" if status == 204 else json.dumps(reply).encode()
        self.send_response(200 if status == 204 else status)
        self.send_header("Content-Type", "text/html" if status == 204 else "application/json")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *_: object) -> None: ...


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def url(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setattr(Server, "refuses", {}, raising=False)
    monkeypatch.setattr(Server, "asked", [], raising=False)
    with HTTPServer(("127.0.0.1", 0), Server) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/v1"
        server.shutdown()


def model(url: str) -> OwnModel:
    return OwnModel(ModelSettings(base_url=url, api_key="made-up", name="fake"), "max", retries=0)


async def test_a_setting_that_the_server_refuses_is_left_out_from_then_on(url: str) -> None:
    Server.refuses = {
        '"reasoning_effort": "max"': (400, NO_MAX),
        '"reasoning_effort"': (400, NO_EFFORT),
        '"max_completion_tokens"': (422, TOO_MANY),
    }
    client = model(url)

    await client.check()
    await client.new_conversation().generate([UserMessage(content="Hello")], {})

    kept = [
        {name: body.get(name) for name in ("reasoning_effort", "max_completion_tokens", "top_p")}
        for body in Server.asked
    ]
    assert kept == [
        {"reasoning_effort": "max", "max_completion_tokens": 64_000, "top_p": 1.0},
        {"reasoning_effort": "high", "max_completion_tokens": 64_000, "top_p": 1.0},
        {"reasoning_effort": None, "max_completion_tokens": 64_000, "top_p": 1.0},
        {"reasoning_effort": None, "max_completion_tokens": None, "top_p": 1.0},
        {"reasoning_effort": None, "max_completion_tokens": None, "top_p": 1.0},
    ]


@pytest.mark.parametrize(
    ("status", "message", "advice"),
    [
        (401, "Incorrect API key provided.", "refuses MODEL_API_KEY: Incorrect API key"),
        (404, "The model does not exist.", "Check MODEL_NAME and MODEL_BASE_URL"),
        (400, "fake does not support tools", "says: fake does not support tools"),
        (429, "You exceeded your current quota.", "says: You exceeded your current quota."),
        (204, "a web page", "MODEL_BASE_URL usually ends in /v1"),
    ],
)
async def test_a_model_that_cannot_be_used_is_explained_in_one_line(
    status: int, message: str, advice: str, url: str
) -> None:
    Server.refuses = {"": (status, message)}

    with pytest.raises(ModelError, match=advice) as error:
        await model(url).check()

    assert "\n" not in str(error.value)


async def test_a_wrong_address_is_explained() -> None:
    with pytest.raises(ModelError, match=r"Can't reach .* Check MODEL_BASE_URL"):
        await model("http://127.0.0.1:1/v1").check()


async def test_a_full_context_is_summarised_whatever_the_server_calls_it(url: str) -> None:
    Server.refuses = {"": (400, "This model's maximum context length is 32768 tokens.")}

    with pytest.raises(ContextOverflowError):
        await model(url).generate([UserMessage(content="Hello")], {})


def test_the_reply_leaves_room_in_a_small_context() -> None:
    settings = ModelSettings(
        base_url="http://localhost:1", api_key="made-up", name="fake", context_window=32_000
    )

    client = OwnModel(settings, "high", retries=0)

    assert (client.context_window_tokens, client.max_tokens) == (32_000, 16_000)
