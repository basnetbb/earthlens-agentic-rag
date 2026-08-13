"""Service and dependency health route."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from earthlens.api.dependencies import get_database_health, get_llm_health
from earthlens.config.settings import Settings, get_settings
from earthlens.schemas.health import DependencyHealth, HealthResponse

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check EarthLens and its required dependencies",
)
def health(
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[DependencyHealth, Depends(get_database_health)],
    llm: Annotated[DependencyHealth, Depends(get_llm_health)],
) -> HealthResponse:
    """Return dependency status without configuration values or secrets."""
    overall_status = (
        "healthy"
        if database.status == "healthy" and llm.status in {"healthy", "disabled"}
        else "degraded"
    )
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        status=overall_status,
        checked_at=datetime.now(UTC),
        dependencies={"database": database, "llm": llm},
    )
