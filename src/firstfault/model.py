"""The model client shared by both agents and the answer matcher."""

from collections.abc import Sequence
from copy import copy
from typing import Any, Literal, Protocol, Self

from openai import BadRequestError
from pydantic import BaseModel
from stirrup.clients.chat_completions_client import ChatCompletionsClient
from stirrup.core.exceptions import ContextOverflowError
from stirrup.core.models import AssistantMessage, ChatMessage, LLMClient, TokenUsage, Tool

from firstfault.settings import ModelSettings

MAX_OUTPUT_TOKENS = 64_000
RETRIES = 30
# Longer than any full-length reply takes. Without it, a lost connection would hang a run forever.
TIMEOUT_SECONDS = 900


class Conversations(LLMClient, Protocol):
    def new_conversation(self) -> LLMClient: ...


class ModelClient(ChatCompletionsClient):
    """Stirrup's client with the rules page's settings, recording the tokens of every call."""

    def __init__(
        self,
        settings: ModelSettings,
        effort: Literal["low", "high", "max"],
        retries: int = RETRIES,
    ) -> None:
        super().__init__(
            settings.name,
            min(MAX_OUTPUT_TOKENS, settings.context_window // 2),
            context_window_tokens=settings.context_window,
            base_url=settings.base_url,
            api_key=settings.api_key.get_secret_value(),
            reasoning_effort=effort,
            timeout=TIMEOUT_SECONDS,
            max_retries=retries,
            # DeepSeek's recommended values, which the rules page puts before its own default.
            kwargs={"temperature": 1.0, "top_p": 1.0},
        )
        self.usage: list[TokenUsage] = []
        self.conversations = [self.usage]

    def new_conversation(self) -> Self:
        """Keep the tokens apart, because each conversation has its own cached history."""
        conversation = copy(self)
        conversation.usage = []
        self.conversations.append(conversation.usage)
        return conversation

    async def generate(
        self, messages: list[ChatMessage], tools: dict[str, Tool[Any, Any]]
    ) -> AssistantMessage:
        try:
            message = await super().generate(messages, tools)
        except BadRequestError as error:
            # Without this, Stirrup would crash on a full context instead of summarising it.
            if "ContextWindowExceededError" in str(error):
                raise ContextOverflowError(str(error)) from error
            raise
        self.usage.append(message.token_usage)
        return message


class Prices(BaseModel, frozen=True):
    """US dollars per million tokens."""

    fresh_input: float
    cached_input: float
    output: float


# The model runs on a private server, so costs are what the same tokens would cost elsewhere: the
# median of the 58 OpenRouter providers of deepseek-v4.1-flash-1017 on 2026-12-26.
PUBLIC_PRICES = Prices(fresh_input=0.15, cached_input=0.0042, output=0.60)


def public_cost(usage: Sequence[TokenUsage], prices: Prices = PUBLIC_PRICES) -> float:
    """Price a run, assuming each call reads the previous call's input from the cache."""
    total = 0.0
    previous = 0
    for call in usage:
        cached = previous if call.input >= previous else 0
        total += cached * prices.cached_input
        total += (call.input - cached) * prices.fresh_input
        total += call.output * prices.output
        previous = call.input
    return total / 1_000_000
