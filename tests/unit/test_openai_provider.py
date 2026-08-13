"""OpenAI Responses adapter normalization without live API calls."""

from types import SimpleNamespace

import pytest

from earthlens.llm.openai_provider import OpenAIResponsesProvider
from earthlens.llm.provider import LLMProviderError
from earthlens.llm.schema import GROUNDING_RESPONSE_SCHEMA


class FakeResponses:
    def __init__(self) -> None:
        self.request: dict[str, object] = {}

    def create(self, **kwargs: object) -> SimpleNamespace:
        self.request = kwargs
        return SimpleNamespace(
            output_text='{"answer":"Grounded. [1]"}',
            model="test-model-snapshot",
            id="resp_123",
            usage=SimpleNamespace(input_tokens=17, output_tokens=8),
        )


def test_openai_responses_provider_normalizes_text_usage_and_privacy_flags() -> None:
    responses = FakeResponses()
    client = SimpleNamespace(responses=responses)
    provider = OpenAIResponsesProvider(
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
    assert result.model == "test-model-snapshot"
    assert result.usage.input_tokens == 17
    assert responses.request["store"] is False
    assert responses.request["text"] == {
        "format": {
            "type": "json_schema",
            "name": "earthlens_grounded_answer",
            "strict": True,
            "schema": GROUNDING_RESPONSE_SCHEMA,
        }
    }
    assert "temperature" not in responses.request


def test_openai_responses_provider_normalizes_sdk_failures() -> None:
    class FailingResponses:
        def create(self, **kwargs: object) -> None:
            del kwargs
            raise RuntimeError("provider detail that must stay behind the adapter")

    provider = OpenAIResponsesProvider(
        api_key="test-only",
        model="configured-model",
        timeout_seconds=1,
        max_retries=0,
        client=SimpleNamespace(responses=FailingResponses()),
    )

    with pytest.raises(LLMProviderError, match="configured LLM provider request failed"):
        provider.generate(
            instructions="Use evidence only.",
            user_prompt="Question and evidence",
            temperature=None,
            max_output_tokens=300,
        )
