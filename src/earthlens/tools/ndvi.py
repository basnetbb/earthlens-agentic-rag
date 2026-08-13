"""NDVI orchestration and reproducible PNG rendering."""

from pathlib import Path
from uuid import uuid4

import matplotlib
import numpy as np
from pyproj import Geod

from earthlens.schemas.geospatial import (
    BBox,
    MaskConfiguration,
    NdviProvenance,
    NdviResponse,
)
from earthlens.tools.landsat import (
    ALGORITHM_VERSION,
    QA_PIXEL_CIRRUS_BIT,
    QA_PIXEL_REQUIRED_BITS,
    QA_RADSAT_NIR_BIT,
    QA_RADSAT_RED_BIT,
    REFLECTANCE_OFFSET,
    REFLECTANCE_SCALE,
    calculate_ndvi,
)
from earthlens.tools.raster import LandsatRasterReader
from earthlens.tools.stac import StacClient

matplotlib.use("Agg")
from matplotlib import pyplot as plt


def bbox_area_km2(bbox: BBox) -> float:
    """Calculate ellipsoidal WGS84 polygon area for an axis-aligned bbox."""
    west, south, east, north = bbox
    geod = Geod(ellps="WGS84")
    area, _ = geod.polygon_area_perimeter([west, east, east, west], [south, south, north, north])
    return abs(area) / 1_000_000


def validate_aoi_area(bbox: BBox, maximum_km2: float) -> None:
    area = bbox_area_km2(bbox)
    if area > maximum_km2:
        raise ValueError(f"bbox area {area:.2f} km² exceeds the {maximum_km2:g} km² limit")


class NdviService:
    def __init__(
        self,
        *,
        stac_client: StacClient,
        raster_reader: LandsatRasterReader,
        artifact_dir: Path,
        stac_api: str,
    ) -> None:
        self.stac_client = stac_client
        self.raster_reader = raster_reader
        self.artifact_dir = artifact_dir
        self.stac_api = stac_api

    def analyze(self, item_id: str, bbox: BBox, mask: MaskConfiguration) -> NdviResponse:
        scene = self.stac_client.get_item(item_id)
        inputs = self.raster_reader.read(scene.asset_hrefs, bbox)
        result = calculate_ndvi(
            inputs.red,
            inputs.nir,
            inputs.qa_pixel,
            inputs.qa_radsat,
            configuration=mask,
            source_masks=inputs.source_masks,
        )
        artifact_name = f"{uuid4()}.png"
        output_path = self.artifact_dir / "ndvi" / artifact_name
        self._render_png(
            result.array,
            output_path,
            item_id,
            scene.candidate.acquired_at.date().isoformat(),
        )
        masked_bits = list(QA_PIXEL_REQUIRED_BITS)
        if mask.exclude_cirrus:
            masked_bits.append(QA_PIXEL_CIRRUS_BIT)
        warnings: list[str] = []
        if result.masked_pixel_fraction > 0.8:
            warnings.append("More than 80% of AOI pixels were masked by quality rules.")
        return NdviResponse(
            item_id=item_id,
            platform=scene.candidate.platform,
            acquired_at=scene.candidate.acquired_at,
            bbox=bbox,
            statistics=result.statistics,
            valid_pixel_count=result.valid_pixel_count,
            total_pixel_count=result.total_pixel_count,
            masked_pixel_fraction=result.masked_pixel_fraction,
            processing_parameters=mask,
            source_assets=scene.asset_keys,
            png_artifact=f"/artifacts/ndvi/{artifact_name}",
            provenance=NdviProvenance(
                algorithm="normalized_difference_vegetation_index",
                algorithm_version=ALGORITHM_VERSION,
                collection_id=scene.candidate.collection_id,
                reflectance_scale=REFLECTANCE_SCALE,
                reflectance_offset=REFLECTANCE_OFFSET,
                qa_pixel_masked_bits=masked_bits,
                qa_radsat_masked_bits=[QA_RADSAT_RED_BIT, QA_RADSAT_NIR_BIT],
                water_masked=mask.exclude_water,
                cirrus_masked=mask.exclude_cirrus,
                stac_api=self.stac_api,
                processing_crs=inputs.crs,
                raster_shape=(result.array.shape[0], result.array.shape[1]),
                raster_transform=inputs.transform,
                processing_bounds=inputs.bounds,
            ),
            warnings=warnings,
            limitations=[
                "Scene-level cloud cover describes the full scene, not this AOI.",
                "NDVI is derived from one acquisition and is not a change or trend analysis.",
                "Water is preserved unless exclude_water is explicitly enabled.",
            ],
        )

    @staticmethod
    def _render_png(
        ndvi: np.ma.MaskedArray, output_path: Path, item_id: str, acquired_date: str
    ) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        colormap = plt.get_cmap("RdYlGn").with_extremes(bad="#4a4a4a")
        figure, axis = plt.subplots(figsize=(7, 5), constrained_layout=True)
        image = axis.imshow(ndvi, cmap=colormap, vmin=-1, vmax=1)
        axis.set_title(f"Landsat NDVI — {item_id}\n{acquired_date}")
        axis.set_xlabel("Pixel column (masked pixels shown gray)")
        axis.set_ylabel("Pixel row")
        figure.colorbar(image, ax=axis, label="NDVI (valid range -1 to 1)")
        figure.savefig(output_path, dpi=140, format="png")
        plt.close(figure)
