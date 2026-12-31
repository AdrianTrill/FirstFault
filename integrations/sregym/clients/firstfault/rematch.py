"""Lets FirstFault and HolmesGPT diagnose the same broken cluster, three times each, all at once.

HolmesGPT runs through SREGym's own client, with the prompt and the tools that it gets there. Only
the diagnosis is compared, because FirstFault doesn't change a cluster.
"""

import json
import os
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import urlsplit

from clients.firstfault import conductor
from clients.firstfault.investigator import investigate
from clients.holmesgpt.driver import DIAGNOSE, HolmesRun, application_text

REPEATS = 3
# What SREGym gives an agent for a diagnosis, less the time to hand it in.
SECONDS = 1770

type App = dict[str, Any]
type Tool = Callable[[App, str, Path], str]


def firstfault(app: App, model_url: str, logs: Path) -> str:
    return investigate(app, model_url, logs, SECONDS)


def holmesgpt(app: App, model_url: str, logs: Path) -> str:
    logs.mkdir(parents=True)
    # HolmesGPT's part of the client reads it from here. Every run has a process of its own.
    os.environ["AGENT_API_BASE"] = model_url
    prompt = DIAGNOSE.format(application=application_text(app), minutes=SECONDS // 60)
    run = HolmesRun(logs, os.environ["AGENT_MODEL_ID"])
    with TemporaryDirectory(prefix="holmes-") as workspace:
        # It writes a file when it starts, and reads it back. Copies that share it disturb each other.
        os.environ["HOLMES_CONFIGPATH_DIR"] = workspace
        return run.run_stage("diagnosis", prompt, SECONDS, Path(workspace)) or ""


def play(tool: Tool, app: App, base: str, repeat: int, logs: Path) -> None:
    """Run one tool, and write down its answer. An error is none, so such a run is repeated."""
    name = f"{tool.__name__}-{repeat}"
    started = time.monotonic()
    # The address tells the calls of the runs apart, for `firstfault sregym meter`.
    address = f"{base}/{name}"
    calls = urlsplit(address).path.removeprefix("/")
    record: dict[str, Any] = {"tool": tool.__name__, "repeat": repeat, "calls": calls}
    try:
        record["answer"] = tool(app, f"{address}/v1", logs / name)
    except Exception as error:
        record["error"] = f"{type(error).__name__}: {error}"
    record["seconds"] = round(time.monotonic() - started, 1)
    (logs / f"{name}.json").write_text(json.dumps(record, indent=1), "utf-8")


def main() -> None:
    app = conductor.wait_for_problem()
    logs = Path(os.environ["AGENT_LOGS_DIR"]) / "rematch"
    logs.mkdir()
    (logs / "app.json").write_text(json.dumps(app, indent=1), "utf-8")
    base = os.environ["AGENT_API_BASE"].rstrip("/")
    tools = (firstfault, holmesgpt)
    with ProcessPoolExecutor(REPEATS * len(tools)) as everyone:
        for repeat in range(1, REPEATS + 1):
            for tool in tools:
                everyone.submit(play, tool, app, base, repeat, logs)
    # The answers are graded later. An empty one ends the run without asking SREGym's judge.
    conductor.submit("diagnosis", "")


if __name__ == "__main__":
    main()
