"""Operational metrics endpoint for the monitoring dashboard."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from earthlens.api.dependencies import get_monitoring_store
from earthlens.db.monitoring_store import MonitoringStore
from earthlens.schemas.monitoring import MonitoringSummary

router = APIRouter(prefix="/api/v1", tags=["monitoring"])


@router.get(
    "/monitoring/summary",
    response_model=MonitoringSummary,
    summary="Return privacy-safe application metrics",
)
def monitoring_summary(
    store: Annotated[MonitoringStore, Depends(get_monitoring_store)],
    days: Annotated[int, Query(ge=1, le=90)] = 14,
) -> MonitoringSummary:
    return store.summarize(window_days=days)
