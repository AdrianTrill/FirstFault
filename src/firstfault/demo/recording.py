"""Stands in for the model with what it asked and answered in a recorded run.

Only the model is recorded. The outage is made up again each time, and every query really runs.
Running this module with the path of a transcript turns that run into the new recording.
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, TypeAdapter
from stirrup.core.models import AssistantMessage, ChatMessage, Tool, ToolCall

FILE = Path(__file__).with_name("recording.json")
# Slow enough to follow, but much faster than the model was.
PAUSE = 0.6


class Turn(BaseModel):
    # When the model's reply came, counted from the start of the run.
    seconds: float
    calls: list[tuple[str, dict[str, Any]]]


TURNS = TypeAdapter(list[Turn])


class Recording:
    model_slug = "recording"
    context_window_tokens = 1_000_000

    def __init__(self, pause: float = PAUSE) -> None:
        self._turns = iter(TURNS.validate_json(FILE.read_bytes()))
        self._pause = pause
        self._seconds = 0.0

    def clock(self) -> float:
        """The time in the recorded run."""
        return self._seconds

    def new_conversation(self) -> Self:
        return self

    async def generate(
        self, messages: list[ChatMessage], tools: dict[str, Tool[Any, Any]]
    ) -> AssistantMessage:
        await asyncio.sleep(self._pause)
        turn = next(self._turns)
        self._seconds = turn.seconds
        return AssistantMessage(
            blocks=[ToolCall(name=name, arguments=json.dumps(given)) for name, given in turn.calls]
        )


def read_turns(transcript: Path) -> list[Turn]:
    lines = [json.loads(line) for line in transcript.read_text("utf-8").splitlines()]
    return [
        Turn(
            seconds=line["seconds"],
            calls=[
                (block["name"], json.loads(block["arguments"]))
                for block in line["content"]["blocks"]
                if block["kind"] == "tool_call"
            ],
        )
        for line in lines
        if line["kind"] == "assistant"
    ]


if __name__ == "__main__":
    FILE.write_bytes(TURNS.dump_json(read_turns(Path(sys.argv[1])), indent=1) + b"\n")
