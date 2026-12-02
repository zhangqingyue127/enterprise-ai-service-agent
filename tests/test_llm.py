import pytest
from pydantic import ValidationError

from enterprise_agent.llm import (
    AssistantMessage, FakeLLM, LLMClient, ModelResponse, TextMessage, TokenUsage,
    ToolCall, ToolDefinition, ToolResult,
)


def test_scripted_chat_preserves_tool_call_and_usage():
    call = ToolCall(id="call-1", name="read_status", arguments={"item": 7})
    requested = ModelResponse(model_id="offline", finish_reason="tool_calls", tool_calls=(call,))
    answered = ModelResponse(
        model_id="offline", finish_reason="stop", text="Ready.",
        usage=TokenUsage(prompt_tokens=9, completion_tokens=2, total_tokens=11),
    )
    client: LLMClient = FakeLLM([requested, answered])
    user = TextMessage(role="user", content="Read item 7.")
    tool = ToolDefinition(
        name="read_status", description="Read a test status.", parameters={"type": "object"},
    )

    first = client.chat([user], tools=[tool])
    assert (first.model_id, first.finish_reason, first.usage, first.text) == (
        "offline", "tool_calls", None, None
    )
    assert first.tool_calls[0].arguments == {"item": 7}
    assert first.tool_calls[0].name == tool.name
    result = ToolResult(tool_call_id=first.tool_calls[0].id, content="ready")
    assert result.tool_call_id == "call-1"
    final = client.chat([user, AssistantMessage(tool_calls=first.tool_calls), result])
    assert final.text == "Ready."
    assert final.usage.total_tokens == 11
    with pytest.raises(RuntimeError, match="no scripted responses"):
        client.chat([user])


def test_empty_request_does_not_consume_a_turn():
    expected = ModelResponse(model_id="offline", finish_reason="stop", text="ok")
    client = FakeLLM([expected])
    with pytest.raises(ValueError, match="at least one message"):
        client.chat([])
    assert client.chat([TextMessage(role="user", content="Hello")]) == expected


@pytest.mark.parametrize("field,value", [
    ("id", " "), ("name", ""), ("arguments", "unparsed JSON"), ("unexpected", True),
])
def test_malformed_tool_call_is_rejected(field, value):
    fields = {"id": "call-1", "name": "read_status", "arguments": {}}
    fields[field] = value
    with pytest.raises(ValidationError):
        ToolCall.model_validate(fields)


def test_missing_usage_is_distinct_from_zero_tokens():
    response = ModelResponse(model_id="offline", finish_reason="stop", usage=TokenUsage(total_tokens=0))
    assert response.usage.prompt_tokens is None
    assert response.usage.total_tokens == 0
    with pytest.raises(ValidationError):
        TokenUsage(total_tokens=-1)
