"""Deterministic Landsat analysis endpoints."""

import time
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException

from earthlens.api.dependencies import get_ndvi_service
from earthlens.config.settings import Settings, get_settings
from earthlens.schemas.geospatial import NdviRequest, NdviResponse
from earthlens.tools.landsat import AllPixelsMaskedError
from earthlens.tools.ndvi import NdviService, validate_aoi_area
from earthlens.tools.raster import RasterLimitError, RasterReadError
from earthlens.tools.stac import SceneNotFoundError, StacTimeoutError, StacUpstreamError

router = APIRouter(prefix="/api/v1/analysis", tags=["geospatial"])
logger = structlog.get_logger(__name__)


@router.post(
    "/ndvi",
    response_model=NdviResponse,
    summary="Calculate quality-masked NDVI for one Landsat scene and small AOI",
)
def analyze_ndvi(
    request: NdviRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    service: Annotated[NdviService, Depends(get_ndvi_service)],
) -> NdviResponse:
    started = time.perf_counter()
    status = "failed"
    error_category: str | None = None
    try:
        validate_aoi_area(request.bbox, settings.max_aoi_area_km2)
        result = service.analyze(request.item_id, request.bbox, request.mask)
        status = "succeeded"
        return result
    except SceneNotFoundError as exc:
        error_category = "scene_not_found"
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StacTimeoutError as exc:
        error_category = "upstream_timeout"
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except StacUpstreamError as exc:
        error_category = "upstream_error"
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (AllPixelsMaskedError, RasterLimitError) as exc:
        error_category = "unprocessable_aoi"
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        error_category = "invalid_aoi"
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RasterReadError as exc:
        error_category = "raster_read_error"
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        logger.info(
            "tool_run_completed",
            tool_name="landsat_ndvi",
            status=status,
            error_category=error_category,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )
