"""Provider-neutral chat types and a scripted implementation for offline checks."""

from collections import deque
from collections.abc import Sequence
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, JsonValue, NonNegativeInt, StringConstraints


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ToolCall(Contract):
    id: Identifier
    name: Identifier
    arguments: dict[str, JsonValue]
    # Echo malformed arguments only to correlate a validation error with its call ID.
    invalid_arguments: str | None = None


class ToolDefinition(Contract):
    name: Identifier
    description: str
    parameters: dict[str, JsonValue]


class TextMessage(Contract):
    role: Literal["system", "user"]
    content: str


class AssistantMessage(Contract):
    role: Literal["assistant"] = "assistant"
    content: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()


class ToolResult(Contract):
    role: Literal["tool"] = "tool"
    tool_call_id: Identifier
    content: str


ChatMessage = Annotated[TextMessage | AssistantMessage | ToolResult, Field(discriminator="role")]


class TokenUsage(Contract):
    prompt_cache_hit_tokens: NonNegativeInt | None = None
    prompt_cache_miss_tokens: NonNegativeInt | None = None
    prompt_tokens: NonNegativeInt | None = None
    completion_tokens: NonNegativeInt | None = None
    total_tokens: NonNegativeInt | None = None


class ModelResponse(Contract):
    model_id: Identifier
    finish_reason: str | None
    text: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    usage: TokenUsage | None = None


class LLMClient(Protocol):
    def chat(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolDefinition] | None = None, *, timeout: float = 30
    ) -> ModelResponse:
        """Return a normalized response. Tool execution belongs to the caller."""
        ...


class FakeLLM:
    def __init__(self, responses: Sequence[ModelResponse]) -> None:
        self._responses = deque(responses)

    def chat(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolDefinition] | None = None, *, timeout: float = 30
    ) -> ModelResponse:
        """Consume one scripted turn per call so unexpected retries are visible."""
        if not messages:
            raise ValueError("A chat request needs at least one message.")
        if not self._responses:
            raise RuntimeError("FakeLLM has no scripted responses left.")
        return self._responses.popleft()
