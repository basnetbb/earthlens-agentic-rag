"""Privacy-safe operational monitoring schemas."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class DailyMetric(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date
    responses: int = Field(ge=0)
    average_latency_ms: float = Field(ge=0)
    tokens: int = Field(ge=0)


class CategoryMetric(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    value: int = Field(ge=0)


class MonitoringSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated_at: datetime
    window_days: int = Field(ge=1, le=90)
    total_responses: int = Field(ge=0)
    average_latency_ms: float = Field(ge=0)
    total_tokens: int = Field(ge=0)
    feedback_count: int = Field(ge=0)
    positive_feedback_rate: float | None = Field(default=None, ge=0, le=1)
    daily: list[DailyMetric]
    outcomes: list[CategoryMetric]
    models: list[CategoryMetric]
    retrieval_methods: list[CategoryMetric]
    feedback: list[CategoryMetric]
