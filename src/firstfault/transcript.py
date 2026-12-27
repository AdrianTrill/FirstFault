"""Writes every message of a run to a JSON Lines file while it happens."""

import json
import time
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel
from stirrup.core.models import AssistantMessage, ToolMessage, UserMessage
from stirrup.utils.logging import AgentLoggerBase


class Transcript(AgentLoggerBase):
    """Counts turns too. Branches share the file and the count, and label their lines."""

    def __init__(self, path: Path, step: str = "", parent: "Transcript | None" = None) -> None:
        self.depth = 0
        self.turns = 0
        self._path = path
        self._step = step
        self._parent = parent
        self._start: float = parent._start if parent else time.monotonic()
        if not parent:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")

    def branch(self, step: str) -> "Transcript":
        return Transcript(self._path, step, self)

    def _count_turn(self) -> None:
        self.turns += 1
        if self._parent:
            self._parent._count_turn()

    def _write(self, kind: str, content: object) -> None:
        if isinstance(content, BaseModel):
            content = content.model_dump(mode="json", exclude_none=True)
        seconds = round(time.monotonic() - self._start, 1)
        line = {"seconds": seconds, "step": self._step, "kind": kind, "content": content}
        with self._path.open("a") as file:
            file.write(json.dumps(line) + "\n")

    def assistant_message(
        self, turn: int, max_turns: int, assistant_message: AssistantMessage
    ) -> None:
        self._count_turn()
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
