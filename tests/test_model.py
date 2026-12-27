import json
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from openai import BadRequestError
from stirrup.core.exceptions import ContextOverflowError
from stirrup.core.models import TokenUsage

from firstfault.model import ModelClient, Prices, public_cost
from firstfault.settings import ModelSettings


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class RefusingHandler(BaseHTTPRequestHandler):
    """Refuses every request with a 400, the way a LiteLLM server does."""

    message = ""

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers["Content-Length"]))
        body = json.dumps({"error": {"message": self.message, "code": "400"}}).encode()
        self.send_response(400)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None: ...


@pytest.fixture
def client() -> Iterator[ModelClient]:
    with HTTPServer(("127.0.0.1", 0), RefusingHandler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/v1"
        yield ModelClient(ModelSettings(base_url=url, api_key="secret", name="fake"), effort="max")
        server.shutdown()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("litellm.ContextWindowExceededError: 280035 input tokens", ContextOverflowError),
        ("litellm.BadRequestError: unknown reasoning_effort", BadRequestError),
    ],
)
async def test_a_full_context_reaches_stirrup_as_an_overflow(
    message: str, expected: type[Exception], client: ModelClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(RefusingHandler, "message", message)

    with pytest.raises(expected):
        await client.generate([], {})


def test_public_cost_counts_only_new_input_at_the_full_price() -> None:
    prices = Prices(fresh_input=10, cached_input=1, output=100)
    usage = [
        TokenUsage(input=1_000_000, answer=10_000),
        TokenUsage(input=3_000_000, reasoning=10_000),
        # A smaller input means the history was summarised, so nothing is cached.
        TokenUsage(input=500_000),
    ]

    assert public_cost(usage, prices) == pytest.approx(10 + 1 + (1 + 20) + 1 + 5)
