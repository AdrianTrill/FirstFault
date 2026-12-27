"""A stand-in for the model, so tests are free, offline and repeatable."""

import json
from typing import Any

from stirrup.core.models import AssistantMessage, ChatMessage, TextBlock, Tool, ToolCall


class FakeModel:
    """Gives the prepared replies in order, then keeps talking without using a tool."""

    model_slug = "fake"
    context_window_tokens = 1_000_000

    def __init__(self, *replies: str | AssistantMessage) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[ChatMessage], dict[str, Tool[Any, Any]]]] = []

    async def generate(
        self, messages: list[ChatMessage], tools: dict[str, Tool[Any, Any]]
    ) -> AssistantMessage:
        self.calls.append((list(messages), tools))
        reply = self.replies.pop(0) if self.replies else "Still thinking."
        return reply if isinstance(reply, AssistantMessage) else say(reply)


def say(text: str) -> AssistantMessage:
    return AssistantMessage(blocks=[TextBlock(text=text)])


def use(tool: str, **arguments: object) -> AssistantMessage:
    call = ToolCall.from_provider(provider_id="1", name=tool, arguments=json.dumps(arguments))
    return AssistantMessage(blocks=[call])
