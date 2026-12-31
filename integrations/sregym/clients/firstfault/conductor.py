"""The few calls that an agent makes to SREGym's conductor."""

import os
import time
from typing import Any

import requests

READY = {"diagnosis", "mitigation"}


def wait_for_problem() -> dict[str, Any]:
    """Wait until something is broken, and return what every agent is told about the application."""
    while _get("status").get("stage") not in READY:
        time.sleep(2)
    return _get("get_app")


def submit(stage: str, answer: str) -> None:
    body = {"stage": stage, "solution": answer}
    requests.post(_url("submit"), json=body, timeout=600).raise_for_status()


def _get(path: str) -> dict[str, Any]:
    reply = requests.get(_url(path), timeout=30)
    # The conductor answers with an error until the first problem is set up.
    return reply.json() if reply.ok else {}


def _url(path: str) -> str:
    return f"http://{os.environ['API_HOSTNAME']}:{os.environ.get('API_PORT', '8000')}/{path}"
