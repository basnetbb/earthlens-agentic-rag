"""Anthropic Messages API adapter for provider-neutral grounded synthesis."""

import time
from collections.abc import Callable
from typing import Any

import httpx

from earthlens.llm.provider import LLMProviderError, LLMResult, LLMUsage
from earthlens.llm.schema import GROUNDING_RESPONSE_SCHEMA


class AnthropicMessagesProvider:
    """Normalize an Anthropic Messages API call into the EarthLens contract."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_retries: int,
        client: Any | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model_id = model
        self._api_key = api_key
        self._max_retries = max_retries
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._sleep = sleep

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
            "system": instructions,
            "messages": [{"role": "user", "content": user_prompt}],
            "max_tokens": max_output_tokens,
            "output_config": {
                "format": {
                    "type": "json_schema",
                    "schema": GROUNDING_RESPONSE_SCHEMA,
                }
            },
        }
        if temperature is not None:
            request["temperature"] = temperature
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        try:
            response = self._post_with_retries(headers=headers, request=request)
            payload = response.json()
            content = payload.get("content", [])
            text_blocks = [
                str(block.get("text", ""))
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            text = "".join(text_blocks).strip()
            if not text:
                raise LLMProviderError("the configured LLM provider returned no text")
            usage = payload.get("usage", {})
            return LLMResult(
                text=text,
                model=str(payload.get("model", self.model_id)),
                usage=LLMUsage(
                    input_tokens=int(usage.get("input_tokens", 0)),
                    output_tokens=int(usage.get("output_tokens", 0)),
                ),
                provider_request_id=str(payload.get("id")) if payload.get("id") else None,
            )
        except LLMProviderError:
            raise
        except Exception as exc:
            raise LLMProviderError("the configured LLM provider request failed") from exc

    def _post_with_retries(self, *, headers: dict[str, str], request: dict[str, object]) -> Any:
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers=headers,
                    json=request,
                )
            except httpx.TransportError:
                if attempt >= self._max_retries:
                    raise
                self._sleep(min(2.0**attempt, 4.0))
                continue
            if response.status_code < 400:
                return response
            if response.status_code not in {408, 409, 429} and response.status_code < 500:
                raise LLMProviderError("the configured LLM provider rejected the request")
            if attempt >= self._max_retries:
                raise LLMProviderError("the configured LLM provider request failed")
            self._sleep(min(2.0**attempt, 4.0))
        raise AssertionError("retry loop exited unexpectedly")
