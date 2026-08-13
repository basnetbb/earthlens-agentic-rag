"""Feedback API schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "response_id": "3f34d211-4ed6-48f4-af25-7631784b7cf0",
                    "rating": 1,
                    "comment": "The cited scale-factor explanation was useful.",
                },
                {
                    "conversation_id": "ccce60b1-5535-434f-96ee-10f07ed925d0",
                    "rating": -1,
                },
            ]
        },
    )

    response_id: UUID | None = None
    conversation_id: UUID | None = None
    rating: Literal[-1, 1]
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_reference(self) -> "FeedbackRequest":
        if self.response_id is None and self.conversation_id is None:
            raise ValueError("response_id or conversation_id is required")
        if self.comment is not None:
            normalized = " ".join(self.comment.split())
            self.comment = normalized or None
        return self


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback_id: UUID
    response_id: UUID | None
    conversation_id: UUID | None
    rating: Literal[-1, 1]
    comment: str | None
    created_at: datetime
