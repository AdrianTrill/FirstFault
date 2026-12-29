"""Writes every message of a run to a JSON Lines file while it happens."""

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel
from stirrup.core.models import AssistantMessage, ToolMessage, UserMessage
from stirrup.utils.logging import AgentLoggerBase


class Transcript(AgentLoggerBase):
    """Counts turns too."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.monotonic) -> None:
        self.depth = 0
        self.turns = 0
        self.path = path
        self._clock = clock
        self._start = clock()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", "utf-8")

    @property
    def seconds(self) -> float:
        return round(self._clock() - self._start, 1)

    def _write(self, kind: str, content: object) -> None:
        if isinstance(content, BaseModel):
            content = content.model_dump(mode="json", exclude_none=True)
        line = {"seconds": self.seconds, "kind": kind, "content": content}
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line) + "\n")

    def assistant_message(
        self, turn: int, max_turns: int, assistant_message: AssistantMessage
    ) -> None:
        self.turns += 1
        self._write("assistant", assistant_message)

    def tool_result(self, tool_message: ToolMessage) -> None:
        self._write("tool", tool_message)

    def user_message(self, user_message: UserMessage) -> None:
        self._write("user", user_message)

    def task_message(self, task: str | list[Any]) -> None:
        self._write("task", task)

    def context_summarization_complete(self, summary: str, bridge: str) -> None:
        self._write("summary", summary)

    def context_summarization_start(self, pct_used: float, cutoff: float) -> None: ...

    def on_step(
        self, step: int, tool_calls: int = 0, input_tokens: int = 0, output_tokens: int = 0
    ) -> None: ...

    def debug(self, message: str, *args: object) -> None: ...

    def info(self, message: str, *args: object) -> None: ...

    def warning(self, message: str, *args: object) -> None: ...

    def error(self, message: str, *args: object) -> None: ...

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None: ...
