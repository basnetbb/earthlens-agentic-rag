"""Anthropic Messages adapter normalization without live API calls."""

from typing import Any

from earthlens.llm.anthropic_provider import AnthropicMessagesProvider


class FakeResponse:
    def __init__(self, status_code: int, payload: dict[str, object]) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict[str, object]:
        return self._payload


class FakeClient:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.requests: list[dict[str, Any]] = []

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.requests.append({"url": url, **kwargs})
        return self.responses.pop(0)


def successful_response() -> FakeResponse:
    return FakeResponse(
        200,
        {
            "id": "msg_123",
            "model": "claude-test-snapshot",
            "content": [{"type": "text", "text": '{"answer":"Grounded. [1]"}'}],
            "usage": {"input_tokens": 19, "output_tokens": 7},
        },
    )


def test_anthropic_provider_normalizes_text_usage_and_schema() -> None:
    client = FakeClient([successful_response()])
    provider = AnthropicMessagesProvider(
        api_key="test-only",
        model="configured-model",
        timeout_seconds=1,
        max_retries=0,
        client=client,
    )

    result = provider.generate(
        instructions="Use evidence only.",
        user_prompt="Question and evidence",
        temperature=None,
        max_output_tokens=300,
    )

    assert result.text == '{"answer":"Grounded. [1]"}'
    assert result.model == "claude-test-snapshot"
    assert result.usage.input_tokens == 19
    request = client.requests[0]
    assert request["url"] == "https://api.anthropic.com/v1/messages"
    assert request["headers"]["anthropic-version"] == "2023-06-01"
    assert request["json"]["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in request["json"]


def test_anthropic_provider_retries_transient_status() -> None:
    client = FakeClient([FakeResponse(429, {}), successful_response()])
    delays: list[float] = []
    provider = AnthropicMessagesProvider(
        api_key="test-only",
        model="configured-model",
        timeout_seconds=1,
        max_retries=1,
        client=client,
        sleep=delays.append,
    )

    result = provider.generate(
        instructions="Use evidence only.",
        user_prompt="Question and evidence",
        temperature=None,
        max_output_tokens=300,
    )

    assert result.provider_request_id == "msg_123"
    assert len(client.requests) == 2
    assert delays == [1.0]
