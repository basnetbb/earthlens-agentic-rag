"""Health endpoint response contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DependencyHealth(BaseModel):
    """Safe, normalized status for one service dependency."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["healthy", "unavailable", "disabled"]
    latency_ms: float | None = Field(default=None, ge=0)


class HealthResponse(BaseModel):
    """Versioned service-health response."""

    model_config = ConfigDict(extra="forbid")

    service: str
    version: str
    environment: str
    status: Literal["healthy", "degraded"]
    checked_at: datetime
    dependencies: dict[str, DependencyHealth]
