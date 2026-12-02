"""DeepSeek chat completions for grounded QA and native function calls."""

import json
from collections.abc import Sequence
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

from pydantic import ValidationError

from enterprise_agent.config import Settings, load_settings
from enterprise_agent.llm import AssistantMessage, ChatMessage, LLMClient, ModelResponse, TextMessage, TokenUsage, ToolCall, ToolDefinition


class ProviderError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def wire_message(message: ChatMessage) -> dict:
    if isinstance(message, AssistantMessage) and message.tool_calls:
        return {"role": "assistant", "content": message.content, "tool_calls": [
            {"type": "function", "id": call.id, "function": {"name": call.name,
             "arguments": call.invalid_arguments if call.invalid_arguments is not None else json.dumps(call.arguments)}}
            for call in message.tool_calls]}
    if isinstance(message, AssistantMessage):
        return {"role": "assistant", "content": message.content}
    return message.model_dump()


def parse_call(raw: dict) -> ToolCall:
    function = raw["function"]
    arguments = function["arguments"]
    if raw["type"] != "function" or not isinstance(arguments, str):
        raise ValueError("Invalid function call envelope")
    try:
        parsed = json.loads(arguments)
    except (ValueError, RecursionError):
        parsed = None
    if not isinstance(parsed, dict):
        return ToolCall(id=raw["id"], name=function["name"], arguments={}, invalid_arguments=arguments)
    return ToolCall(id=raw["id"], name=function["name"], arguments=parsed)


class DeepSeekChat:
    def __init__(self, settings: Settings) -> None:
        if not (settings.base_url and settings.api_key and settings.model):
            raise ProviderError("PROVIDER_UNCONFIGURED", "Configure LLM_API_KEY, LLM_BASE_URL and LLM_MODEL.")
        if str(settings.base_url).rstrip("/") not in {"https://api.deepseek.com", "https://api.deepseek.com/v1"}:
            raise ProviderError("PROVIDER_CONFIGURATION", "Use the official DeepSeek HTTPS endpoint.")
        self.key = settings.api_key
        self.model = settings.model
        self.path = settings.base_url.path.rstrip("/") + "/chat/completions"

    def chat(self, messages: Sequence[ChatMessage], tools: Sequence[ToolDefinition] | None = None,
             *, timeout: float = 30) -> ModelResponse:
        if not messages or (not tools and any(not isinstance(m, TextMessage) for m in messages)):
            raise ProviderError("PROVIDER_REQUEST", "Invalid message sequence for this chat mode.")
        payload = {
            "model": self.model, "messages": [wire_message(m) for m in messages], "max_tokens": 1000,
            "thinking": {"type": "disabled"}, "temperature": 0, "stream": False,
        }
        if tools:
            payload["tools"] = [{"type":"function", "function":t.model_dump()} for t in tools]
        else:
            payload["response_format"] = {"type":"json_object"}
        body = json.dumps(payload).encode()
        connection = HTTPSConnection("api.deepseek.com", timeout=min(30, timeout))
        try:
            connection.request("POST", self.path, body=body, headers={
                "Authorization": "Bearer " + self.key.get_secret_value(), "Content-Type": "application/json",
            })
            response = connection.getresponse()
            if response.status != 200:
                raise ProviderError("PROVIDER_HTTP_ERROR", f"DeepSeek returned HTTP {response.status}.")
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ProviderError("PROVIDER_RESPONSE", "The provider response exceeded the size limit.")
        except TimeoutError as exc:
            raise ProviderError("PROVIDER_TIMEOUT", "DeepSeek timed out. Check connectivity before retrying.") from exc
        except (OSError, HTTPException) as exc:
            raise ProviderError("PROVIDER_CONNECTION", "The HTTPS request to DeepSeek failed.") from exc
        finally:
            connection.close()
        try:
            data = json.loads(raw)
            choice = data["choices"][0]
            usage = data.get("usage")
            raw_calls = choice["message"].get("tool_calls")
            if raw_calls is None:
                raw_calls = []
            if not isinstance(raw_calls, list) or (raw_calls and not tools) or len(raw_calls) > 32:
                raise ValueError("Invalid tool call batch")
            return ModelResponse(model_id=data["model"], finish_reason=choice["finish_reason"],
                                 text=choice["message"].get("content") if tools else choice["message"]["content"],
                                 tool_calls=tuple(map(parse_call, raw_calls)),
                                 usage=None if usage is None else
                                 TokenUsage(**{k: usage[k] for k in TokenUsage.model_fields if k in usage}))
        except (IndexError, KeyError, TypeError, ValueError, AttributeError, RecursionError) as exc:
            raise ProviderError("PROVIDER_RESPONSE", "DeepSeek returned an invalid chat response.") from exc


def live_client(env_file: Path | None) -> LLMClient:
    try:
        return DeepSeekChat(load_settings(env_file))
    except (OSError, ValidationError) as exc:
        raise ProviderError("PROVIDER_CONFIGURATION", "Check the selected local provider configuration.") from exc
