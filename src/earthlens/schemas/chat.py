"""Versioned documentation-chat request and response schemas."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "question": "What scale factor applies to Landsat Collection 2 surface reflectance?"
            }
        },
    )

    question: str = Field(min_length=3, max_length=2000)
    conversation_id: UUID | None = None

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 3:
            raise ValueError("question must contain at least three non-whitespace characters")
        return normalized


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: int = Field(ge=1)
    source_id: str
    chunk_id: UUID
    title: str
    url: str
    section: str
    page: int | None = None


class ToolRunSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str
    status: Literal["succeeded", "failed"]


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    citations: list[Citation]
    route: Literal["documentation_question"]
    retrieval_trace_id: UUID
    response_id: UUID
    tool_runs: list[ToolRunSummary]
    limitations: list[str]
    conversation_id: UUID
    abstained: bool
    answer_model: str
    llm_invoked: bool
    generation_status: Literal["not_invoked", "succeeded", "fallback"]
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
