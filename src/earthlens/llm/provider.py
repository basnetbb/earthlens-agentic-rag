"""Narrow provider contract for grounded synthesis."""

from dataclasses import dataclass
from typing import Protocol


class LLMProviderError(RuntimeError):
    """A provider request failed or returned no usable result."""


@dataclass(frozen=True)
class LLMUsage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str
    usage: LLMUsage
    provider_request_id: str | None = None


class LLMProvider(Protocol):
    """Normalize provider output without leaking SDK objects into domain code."""

    model_id: str

    def generate(
        self,
        *,
        instructions: str,
        user_prompt: str,
        temperature: float | None,
        max_output_tokens: int,
    ) -> LLMResult: ...
