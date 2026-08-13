"""Input safety limits for the geospatial endpoints."""

from datetime import date

import pytest
from pydantic import ValidationError

from earthlens.schemas.geospatial import SceneSearchRequest
from earthlens.tools.ndvi import bbox_area_km2, validate_aoi_area


@pytest.mark.parametrize(
    "bbox",
    [
        (10.0, 0.0, -10.0, 1.0),
        (-10.0, 2.0, 10.0, 1.0),
        (-181.0, 0.0, 10.0, 1.0),
        (-10.0, -91.0, 10.0, 1.0),
    ],
)
def test_scene_search_rejects_invalid_bbox(bbox: tuple[float, float, float, float]) -> None:
    with pytest.raises(ValidationError):
        SceneSearchRequest(
            bbox=bbox,
            start_date=date(2024, 1, 1),
            end_date=date(2024, 2, 1),
        )


def test_scene_search_rejects_reversed_dates_and_excessive_limit() -> None:
    with pytest.raises(ValidationError):
        SceneSearchRequest(
            bbox=(-122.51, 47.60, -122.50, 47.61),
            start_date=date(2024, 2, 1),
            end_date=date(2024, 1, 1),
            limit=6,
        )


def test_ellipsoidal_bbox_area_enforces_limit() -> None:
    small = (-122.51, 47.60, -122.50, 47.61)
    assert 0.5 < bbox_area_km2(small) < 2.0
    validate_aoi_area(small, 25.0)
    with pytest.raises(ValueError, match="exceeds"):
        validate_aoi_area((-122.6, 47.5, -122.4, 47.7), 25.0)
