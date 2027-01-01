"""Stands between the tools and the model: gives both the same settings, and counts their tokens.

It also keeps the key and the address of the model's server to itself.
"""

import json
from collections import Counter, defaultdict
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any, Self
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from stirrup.core.models import TokenUsage

from firstfault.model import TIMEOUT_SECONDS, public_cost
from firstfault.runs import Outcome, RunRecord
from firstfault.settings import ModelSettings

# What FirstFault asks for when someone investigates a cluster.
SETTINGS = {"temperature": 1.0, "top_p": 1.0, "reasoning_effort": "high"}


def run_name(tool: str, case: str, repeat: int) -> str:
    return f"{tool}-{case}-{repeat}"


class Meter:
    """Takes any free port, unless one is given. The log keeps the counts for tools elsewhere."""

    def __init__(
        self,
        model: ModelSettings,
        port: int = 0,
        log: Path | None = None,
        host: str = "127.0.0.1",
    ) -> None:
        self.model = model
        self.log = log
        self.calls: defaultdict[str, list[TokenUsage]] = defaultdict(list)
        # Calls that the model's server didn't answer, which is no tool's fault.
        self.failures: Counter[str] = Counter()
        self._server = ThreadingHTTPServer((host, port), partial(_Handler, self))

    def __enter__(self) -> Self:
        Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self._server.shutdown()
        self._server.server_close()

    def start(self, run: str) -> str:
        """Every run gets an address of its own, so that its calls can be told apart."""
        self.calls.pop(run, None)
        self.failures.pop(run, None)
        return f"http://127.0.0.1:{self._server.server_port}/{run}/v1"

    def record(
        self, tool: str, case: str, repeat: int, answer: str | None, seconds: float
    ) -> RunRecord:
        """Write down a finished run, and what it took."""
        calls = self.calls[run_name(tool, case, repeat)]
        return RunRecord(
            agent=tool,
            incident=case,
            repeat=repeat,
            model=self.model.name,
            outcome=Outcome(answer=answer, finished=answer is not None),
            turns=len(calls),
            seconds=round(seconds, 1),
            input_tokens=sum(call.input for call in calls),
            output_tokens=sum(call.output for call in calls),
            public_cost_usd=round(public_cost(calls), 4),
        )

    def pass_on(self, run: str, path: str, body: dict[str, Any]) -> tuple[int, bytes]:
        request = Request(
            self.model.base_url.rstrip("/") + path,
            json.dumps(body | SETTINGS).encode(),
            {
                "Authorization": f"Bearer {self.model.api_key.get_secret_value()}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS) as reply:
                text = reply.read()
        except HTTPError as error:
            self.failures[run] += error.code == 429 or error.code >= 500
            self._write(run, status=error.code)
            with error:
                return error.code, error.read()
        # A lost connection, a timeout, or an address that doesn't answer.
        except OSError as error:
            self.failures[run] += 1
            self._write(run, status=502)
            return 502, json.dumps({"error": {"message": type(error).__name__}}).encode()
        usage = _usage(json.loads(text)["usage"])
        self.calls[run].append(usage)
        self._write(run, status=200, usage=usage.model_dump())
        return 200, text

    def _write(self, run: str, **call: object) -> None:
        if self.log:
            with self.log.open("a", encoding="utf-8") as file:
                file.write(json.dumps({"run": run, **call}) + "\n")


class _Handler(BaseHTTPRequestHandler):
    def __init__(self, meter: Meter, *arguments: Any) -> None:
        self.meter = meter
        super().__init__(*arguments)

    def do_POST(self) -> None:
        run, _, path = self.path.removeprefix("/").partition("/v1")
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        status, text = self.meter.pass_on(run, path, body)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def log_message(self, *_: object) -> None: ...


def _usage(raw: dict[str, Any]) -> TokenUsage:
    reasoning = (raw.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
    return TokenUsage(
        input=raw["prompt_tokens"],
        answer=raw["completion_tokens"] - reasoning,
        reasoning=reasoning,
    )
