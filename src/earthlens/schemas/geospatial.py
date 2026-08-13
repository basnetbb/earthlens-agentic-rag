"""Versioned schemas for Landsat scene search and deterministic NDVI analysis."""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

BBox = Annotated[tuple[float, float, float, float], Field(min_length=4, max_length=4)]


def validate_bbox(bbox: BBox) -> BBox:
    """Validate a non-antimeridian WGS84 bounding box."""
    west, south, east, north = bbox
    if not (-180 <= west <= 180 and -180 <= east <= 180):
        raise ValueError("bbox longitude values must be between -180 and 180")
    if not (-90 <= south <= 90 and -90 <= north <= 90):
        raise ValueError("bbox latitude values must be between -90 and 90")
    if west >= east:
        raise ValueError("bbox west must be less than east; antimeridian AOIs are unsupported")
    if south >= north:
        raise ValueError("bbox south must be less than north")
    return bbox


class SceneSearchRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "bbox": [-122.55, 47.55, -122.50, 47.59],
                "start_date": "2024-07-01",
                "end_date": "2024-08-01",
                "max_cloud_cover": 20,
                "limit": 3,
            }
        },
    )

    bbox: BBox
    start_date: date
    end_date: date
    max_cloud_cover: float = Field(default=20, ge=0, le=100)
    limit: int = Field(default=5, ge=1, le=5)

    @model_validator(mode="after")
    def validate_request(self) -> "SceneSearchRequest":
        validate_bbox(self.bbox)
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self


class RequiredAssets(BaseModel):
    model_config = ConfigDict(extra="forbid")

    red: bool
    nir: bool
    qa_pixel: bool
    qa_radsat: bool


class SceneCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    platform: str
    acquired_at: datetime
    collection_id: str
    cloud_cover: float | None
    bbox: BBox
    required_assets: RequiredAssets
    preview_url: str | None = None


class SceneSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenes: list[SceneCandidate]
    returned: int
    limitations: list[str]


class MaskConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exclude_water: bool = False
    exclude_cirrus: bool = False


class NdviRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "item_id": "LC09_L2SP_047027_20240716_02_T1",
                "bbox": [-122.55, 47.55, -122.50, 47.59],
                "mask": {"exclude_water": False, "exclude_cirrus": False},
            }
        },
    )

    item_id: str = Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9_.-]+$")
    bbox: BBox
    mask: MaskConfiguration = Field(default_factory=MaskConfiguration)

    @model_validator(mode="after")
    def validate_request(self) -> "NdviRequest":
        validate_bbox(self.bbox)
        return self


class NdviStatistics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mean: float
    median: float
    standard_deviation: float
    minimum: float
    maximum: float
    percentile_05: float
    percentile_95: float


class NdviProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    algorithm: str
    algorithm_version: str
    collection_id: str
    reflectance_scale: float
    reflectance_offset: float
    qa_pixel_masked_bits: list[int]
    qa_radsat_masked_bits: list[int]
    water_masked: bool
    cirrus_masked: bool
    stac_api: str
    processing_crs: str
    raster_shape: tuple[int, int]
    raster_transform: tuple[float, float, float, float, float, float]
    processing_bounds: tuple[float, float, float, float]


class NdviResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    platform: str
    acquired_at: datetime
    bbox: BBox
    statistics: NdviStatistics
    valid_pixel_count: int
    total_pixel_count: int
    masked_pixel_fraction: float
    processing_parameters: MaskConfiguration
    source_assets: dict[str, str]
    png_artifact: str
    provenance: NdviProvenance
    warnings: list[str]
    limitations: list[str]
