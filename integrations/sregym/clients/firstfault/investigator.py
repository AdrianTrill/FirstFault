"""Starts FirstFault, which lives in a Python environment of its own."""

import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from clients.firstfault.bridge import bridge

PROGRAM = "/opt/firstfault/bin/firstfault"
# Everything that is worth keeping of a run. The collected data is too large.
RECORDS = ("report.txt", "transcript.jsonl", "report.html")


def question(app: dict[str, Any]) -> str:
    """The same facts that SREGym's client for HolmesGPT passes on."""
    return (
        f"Something is wrong with the application {app['app_name']} in "
        f"{', '.join(app['namespaces'])}. {app['descriptions']}"
    )


def save(app: dict[str, Any], folder: Path) -> None:
    """Keep what FirstFault reads here, for an investigation on another computer."""
    with bridge() as address:
        command = [PROGRAM, "sregym", "save", str(folder), *_sources(app, address)]
        subprocess.run(command, check=True)


def investigate(app: dict[str, Any], model_url: str, logs: Path, seconds: float) -> str:
    """Return FirstFault's report, or nothing if it runs out of time."""
    logs.mkdir(parents=True)
    with bridge() as address, TemporaryDirectory(prefix="firstfault-") as home:
        model = {
            "MODEL_BASE_URL": model_url,
            "MODEL_API_KEY": os.environ.get("AGENT_API_KEY", "none"),
            "MODEL_NAME": os.environ["AGENT_MODEL_ID"].removeprefix("openai/"),
        }
        command = [PROGRAM, "investigate", question(app), *_sources(app, address)]
        with (logs / "output.txt").open("w") as output:
            try:
                subprocess.run(
                    command,
                    env=os.environ | model | {"HOME": home},
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    timeout=seconds,
                )
            except subprocess.TimeoutExpired:
                return ""
        for name in RECORDS:
            for found in Path(home).glob(f".firstfault/*/*/{name}"):
                shutil.copy(found, logs / name)
    report = logs / "report.txt"
    return report.read_text("utf-8") if report.exists() else ""


def _sources(app: dict[str, Any], address: str) -> list[str]:
    namespaces = [f"--namespace={name}" for name in app["namespaces"]]
    return [*namespaces, f"--prometheus={address}/prometheus", f"--jaeger={address}/jaeger"]
