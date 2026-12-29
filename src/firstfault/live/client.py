"""The client for people's own models. It finds out what their server accepts.

The benchmark's client is strict, because both agents need the same settings. Here, an answer with
fewer settings is better than none.
"""

import re
from typing import Any

from openai import (
    APIConnectionError,
    AuthenticationError,
    BadRequestError,
    DefaultAsyncHttpxClient,
    NotFoundError,
    OpenAIError,
    PermissionDeniedError,
    UnprocessableEntityError,
    omit,
)
from pydantic import BaseModel
from stirrup.core.exceptions import ContextOverflowError, OutputTokenLimitError
from stirrup.core.models import AssistantMessage, ChatMessage, Tool, ToolResult, UserMessage

from firstfault.model import ModelClient

# How servers name the settings that they refuse.
EFFORT = re.compile(r"reasoning|thinking|effort", re.IGNORECASE)
OPTIONAL = {
    "max_completion_tokens": re.compile(r"max_\w*tokens|(completion|output) tokens", re.IGNORECASE),
    "temperature": re.compile(r"temperature", re.IGNORECASE),
    "top_p": re.compile(r"top_p", re.IGNORECASE),
}
TOO_LONG = re.compile(r"context|too long", re.IGNORECASE)
LONGEST_REASON = 300


class ModelError(RuntimeError):
    """The model can't be used. The message says why, and what to check."""


class Nothing(BaseModel):
    pass


READY = Tool[Nothing, None](
    name="ready",
    description="Say that you are ready.",
    parameters=Nothing,
    executor=lambda _: ToolResult(content=""),
)


class OwnModel(ModelClient):
    async def check(self) -> None:
        """Send one small request, so that a wrong setting shows before the cluster is read."""
        usual = self._client
        # Its own connection, because this one can't outlive the event loop.
        async with usual.copy(max_retries=1, http_client=DefaultAsyncHttpxClient()) as trial:
            self._client = trial
            try:
                await self.generate([UserMessage(content="Call the tool.")], {READY.name: READY})
            except AttributeError as error:
                raise ModelError(
                    f"{usual.base_url} doesn't answer like an OpenAI-compatible API. "
                    "MODEL_BASE_URL usually ends in /v1."
                ) from error
            finally:
                self._client = usual

    async def generate(
        self, messages: list[ChatMessage], tools: dict[str, Tool[Any, Any]]
    ) -> AssistantMessage:
        while True:
            try:
                return await super().generate(messages, tools)
            except (BadRequestError, UnprocessableEntityError) as error:
                reason = _reason(error)
                if self._gives_up_a_setting(reason):
                    continue
                if TOO_LONG.search(reason):
                    raise ContextOverflowError(reason) from error
                raise ModelError(f"The model's server says: {reason}") from error
            except OpenAIError as error:
                raise ModelError(self._explain(error)) from error
            except OutputTokenLimitError as error:
                raise ModelError("The model's server cut its reply off.") from error

    def _gives_up_a_setting(self, reason: str) -> bool:
        if self._reasoning_effort and EFFORT.search(reason):
            self._reasoning_effort = "high" if self._reasoning_effort == "max" else None
            return True
        for setting, pattern in OPTIONAL.items():
            if self._kwargs.get(setting) is not omit and pattern.search(reason):
                self._kwargs[setting] = omit
                return True
        return False

    def _explain(self, error: OpenAIError) -> str:
        reason = _reason(error)
        if isinstance(error, APIConnectionError):
            return f"Can't reach {self._client.base_url} ({reason}). Check MODEL_BASE_URL."
        if isinstance(error, AuthenticationError | PermissionDeniedError):
            return f"The model's server refuses MODEL_API_KEY: {reason}"
        if isinstance(error, NotFoundError):
            return f"Check MODEL_NAME and MODEL_BASE_URL. The model's server says: {reason}"
        return f"The model's server says: {reason}"


def _reason(error: OpenAIError) -> str:
    """What the server said, without everything around it."""
    body = getattr(error, "body", None)
    said = body.get("message") if isinstance(body, dict) else None
    text = " ".join(str(said or error.__cause__ or error).split())
    return text if len(text) <= LONGEST_REASON else f"{text[:LONGEST_REASON]}..."
