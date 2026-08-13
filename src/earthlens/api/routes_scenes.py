"""Constrained Landsat scene-search endpoint."""

import time
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException

from earthlens.api.dependencies import get_stac_client
from earthlens.config.settings import Settings, get_settings
from earthlens.schemas.geospatial import SceneSearchRequest, SceneSearchResponse
from earthlens.tools.ndvi import validate_aoi_area
from earthlens.tools.stac import StacClient, StacTimeoutError, StacUpstreamError

router = APIRouter(prefix="/api/v1/scenes", tags=["geospatial"])
logger = structlog.get_logger(__name__)


@router.post(
    "/search",
    response_model=SceneSearchResponse,
    summary="Search Landsat 8/9 Collection 2 Level-2 scenes",
)
def search_scenes(
    request: SceneSearchRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    stac_client: Annotated[StacClient, Depends(get_stac_client)],
) -> SceneSearchResponse:
    started = time.perf_counter()
    status = "failed"
    error_category: str | None = None
    try:
        validate_aoi_area(request.bbox, settings.max_aoi_area_km2)
        date_span = (request.end_date - request.start_date).days
        if date_span > settings.stac_max_date_range_days:
            error_category = "invalid_date_range"
            raise HTTPException(
                status_code=422,
                detail=f"date range exceeds {settings.stac_max_date_range_days} days",
            )
        if request.limit > settings.stac_max_results:
            error_category = "invalid_limit"
            raise HTTPException(
                status_code=422,
                detail=f"limit exceeds configured maximum of {settings.stac_max_results}",
            )
        scenes = stac_client.search(
            bbox=request.bbox,
            start_date=request.start_date,
            end_date=request.end_date,
            max_cloud_cover=request.max_cloud_cover,
            limit=request.limit,
        )
        status = "succeeded"
        return SceneSearchResponse(
            scenes=[scene.candidate for scene in scenes],
            returned=len(scenes),
            limitations=[
                "Cloud cover is scene-level metadata and may not represent the requested AOI.",
                "Preview references are display-only and are not analysis inputs.",
            ],
        )
    except ValueError as exc:
        error_category = "invalid_aoi"
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except StacTimeoutError as exc:
        error_category = "upstream_timeout"
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except StacUpstreamError as exc:
        error_category = "upstream_error"
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        logger.info(
            "tool_run_completed",
            tool_name="landsat_stac_search",
            status=status,
            error_category=error_category,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )
