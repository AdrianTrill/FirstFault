"""Both tools in a fixed version, started the way their documentation says.

Every run gets an empty home folder, so that no run knows anything from an earlier one.
"""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from firstfault.holmes.cases import FOLDER, VERSION
from firstfault.model import MAX_OUTPUT_TOKENS

PROGRAMS = FOLDER / "programs"
PYTHON = "3.12"
# The tools that HolmesGPT's own tests switch on, but for the one that needs an account.
HOLMES_CONFIG = Path(__file__).with_name("holmes_config.yaml")


@dataclass(frozen=True)
class Start:
    command: list[str]
    environment: dict[str, str]


class Tool(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def package(self) -> str: ...
    def start(self, question: str, url: str, model: str, home: Path) -> Start: ...
    def answer(self, home: Path) -> str | None: ...


class FirstFault:
    name = "firstfault"
    package = "git+https://github.com/AdrianTrill/FirstFault@v0.1.0"

    def start(self, question: str, url: str, model: str, home: Path) -> Start:
        return Start(
            [str(PROGRAMS / "firstfault"), "investigate", question],
            {"MODEL_BASE_URL": url, "MODEL_API_KEY": "none", "MODEL_NAME": model},
        )

    def answer(self, home: Path) -> str | None:
        reports = [*home.glob(".firstfault/*/*/report.txt")]
        return reports[0].read_text("utf-8") if reports else None


@dataclass(frozen=True)
class HolmesGPT:
    context_window: int
    name = "holmesgpt"
    package = f"holmesgpt=={VERSION}"

    def start(self, question: str, url: str, model: str, home: Path) -> Start:
        (home / ".holmes").mkdir()
        shutil.copy(HOLMES_CONFIG, home / ".holmes" / "config.yaml")
        options = ["--no-interactive", f"--model=openai/{model}", "--json-output-file=answer.json"]
        return Start(
            [str(PROGRAMS / "holmes"), "ask", question, *options],
            {
                "OPENAI_API_BASE": url,
                "OPENAI_API_KEY": "none",
                # LiteLLM doesn't know this model's limits.
                "OVERRIDE_MAX_CONTENT_SIZE": str(self.context_window),
                "OVERRIDE_MAX_OUTPUT_TOKEN": str(MAX_OUTPUT_TOKENS),
            },
        )

    def answer(self, home: Path) -> str | None:
        path = home / "answer.json"
        return json.loads(path.read_text("utf-8"))["result"] or None if path.exists() else None


def install(tool: Tool) -> None:
    places = {"UV_TOOL_DIR": str(PROGRAMS / "environments"), "UV_TOOL_BIN_DIR": str(PROGRAMS)}
    subprocess.run(
        ["uv", "tool", "install", "--quiet", f"--python={PYTHON}", tool.package],
        env=os.environ | places,
        check=True,
    )
