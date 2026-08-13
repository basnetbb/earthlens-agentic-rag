"""OpenAI Responses API adapter for provider-neutral grounded synthesis."""

from typing import Any, cast

from openai import OpenAI

from earthlens.llm.provider import LLMProviderError, LLMResult, LLMUsage
from earthlens.llm.schema import GROUNDING_RESPONSE_SCHEMA


class OpenAIResponsesProvider:
    """Normalize an OpenAI Responses API call into the EarthLens contract."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_retries: int,
        client: Any | None = None,
    ) -> None:
        self.model_id = model
        self._client = client or OpenAI(
            api_key=api_key, timeout=timeout_seconds, max_retries=max_retries
        )

    def generate(
        self,
        *,
        instructions: str,
        user_prompt: str,
        temperature: float | None,
        max_output_tokens: int,
    ) -> LLMResult:
        request: dict[str, object] = {
            "model": self.model_id,
            "instructions": instructions,
            "input": user_prompt,
            "max_output_tokens": max_output_tokens,
            "store": False,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "earthlens_grounded_answer",
                    "strict": True,
                    "schema": GROUNDING_RESPONSE_SCHEMA,
                }
            },
        }
        if temperature is not None:
            request["temperature"] = temperature
        try:
            responses = cast(Any, self._client.responses)
            response = responses.create(**request)
            text = str(response.output_text).strip()
            if not text:
                raise LLMProviderError("the configured LLM provider returned no text")
            usage = response.usage
            return LLMResult(
                text=text,
                model=str(response.model),
                usage=LLMUsage(
                    input_tokens=int(usage.input_tokens) if usage is not None else 0,
                    output_tokens=int(usage.output_tokens) if usage is not None else 0,
                ),
                provider_request_id=str(response.id),
            )
        except LLMProviderError:
            raise
        except Exception as exc:
            raise LLMProviderError("the configured LLM provider request failed") from exc
