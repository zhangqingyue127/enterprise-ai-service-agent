import json
from pathlib import Path

import pytest

from enterprise_agent.config import Settings
from enterprise_agent.llm import AssistantMessage, TextMessage, ToolDefinition, ToolResult
from enterprise_agent.provider import DeepSeekChat, ProviderError, live_client


def settings(url="https://api.deepseek.com/v1"):
    return Settings(api_key="synthetic-key", base_url=url, model="test-model")


def test_missing_or_unrecognized_destination_prevents_a_request():
    with pytest.raises(ProviderError, match="Configure"):
        live_client(None)
    with pytest.raises(ProviderError, match="official"):
        DeepSeekChat(settings("https://example.invalid"))
    with pytest.raises(ProviderError, match="configuration"):
        live_client(Path("missing-test-config"))


class Transport:
    def __init__(self, status, raw):
        self.status, self.raw = status, raw
        self.requests = []
        self.closed = False

    def request(self, method, path, body, headers):
        self.requests.append((method, path, json.loads(body), headers))

    def getresponse(self):
        if isinstance(self.raw, Exception):
            raise self.raw
        return self

    def read(self, size):
        return self.raw[:size]

    def close(self):
        self.closed = True


def test_json_request_is_bounded_and_usage_can_be_missing(monkeypatch):
    response = {"choices":[{"finish_reason":"stop","message":{"content":"{}"}}], "model":"test-model"}
    transport = Transport(200, json.dumps(response).encode())
    monkeypatch.setattr("enterprise_agent.provider.HTTPSConnection", lambda host, timeout: transport)
    answer = DeepSeekChat(settings()).chat([TextMessage(role="user", content="Reply in json")])
    method, path, payload, headers = transport.requests[0]
    assert method == "POST" and path == "/v1/chat/completions"
    assert payload["max_tokens"] == 1000 and payload["response_format"] == {"type":"json_object"}
    assert headers["Authorization"] == "Bearer synthetic-key" and transport.closed
    assert answer.usage is None and answer.text == "{}"


@pytest.mark.parametrize("status,raw,code", [
    (401,b"synthetic-secret","PROVIDER_HTTP_ERROR"),
    (302,b"other host","PROVIDER_HTTP_ERROR"),
    (200,b"not json","PROVIDER_RESPONSE"),
    (200,b"x"*65537,"PROVIDER_RESPONSE"),
    (200,TimeoutError(),"PROVIDER_TIMEOUT"),
])
def test_transport_errors_are_bounded_redacted_and_never_retried(monkeypatch,status,raw,code):
    transport = Transport(status, raw)
    monkeypatch.setattr("enterprise_agent.provider.HTTPSConnection", lambda host, timeout: transport)
    with pytest.raises(ProviderError) as exc:
        DeepSeekChat(settings()).chat([TextMessage(role="user",content="Question")])
    assert exc.value.code == code and "synthetic-secret" not in str(exc.value)
    assert len(transport.requests) == 1 and transport.closed


def test_function_round_trip_uses_native_ids_and_json_strings(monkeypatch):
    native = [
        {"type":"function","id":"a","function":{"name":"query_tickets","arguments":'{"limit":2}'}},
        {"type":"function","id":"b","function":{"name":"query_tickets","arguments":"bad JSON"}},
    ]
    def response(reason, msg):
        return Transport(200,json.dumps({"model":"test","choices":[{"finish_reason":reason,"message":msg}]}).encode())
    first = response("tool_calls",{"content":None,"tool_calls":native,"reasoning_content":"hidden"})
    last = response("stop",{"content":"{}"})
    transports = iter([first,last])
    monkeypatch.setattr("enterprise_agent.provider.HTTPSConnection",lambda host,timeout:next(transports))
    client = DeepSeekChat(settings())
    defs = [ToolDefinition(name="query_tickets",description="Query tickets.",parameters={"type":"object"})]
    messages = [TextMessage(role="user",content="List two.")]
    reply = client.chat(messages,defs)
    assert reply.tool_calls[0].arguments == {"limit":2} and reply.tool_calls[1].invalid_arguments == "bad JSON"
    messages += [AssistantMessage(tool_calls=reply.tool_calls), ToolResult(tool_call_id="a",content="ok"),
                 ToolResult(tool_call_id="b",content="invalid")]
    client.chat(messages,defs)
    payload = last.requests[0][2]
    assert payload["tools"] == [{"type":"function","function":defs[0].model_dump()}]
    assert "response_format" not in payload and "hidden" not in json.dumps(payload)
    assert [m["tool_call_id"] for m in payload["messages"][-2:]] == ["a","b"]
    wire = payload["messages"][1]["tool_calls"]
    assert json.loads(wire[0]["function"]["arguments"]) == {"limit":2} and wire[1] == native[1]
