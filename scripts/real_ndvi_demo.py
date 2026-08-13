"""Generate the EarthLens example from a real Landsat Collection 2 scene."""

import argparse
import json
from pathlib import Path

from earthlens.schemas.geospatial import BBox, MaskConfiguration
from earthlens.tools.landsat import (
    ALGORITHM_VERSION,
    QA_PIXEL_REQUIRED_BITS,
    QA_RADSAT_NIR_BIT,
    QA_RADSAT_RED_BIT,
    REFLECTANCE_OFFSET,
    REFLECTANCE_SCALE,
    calculate_ndvi,
)
from earthlens.tools.ndvi import NdviService, bbox_area_km2
from earthlens.tools.raster import LandsatRasterReader, PlanetaryComputerSigner
from earthlens.tools.stac import COLLECTION_ID, PlanetaryComputerStacClient

STAC_API = "https://planetarycomputer.microsoft.com/api/stac/v1"
DEFAULT_ITEM_ID = "LC09_L2SP_045028_20240718_02_T1"
DEFAULT_BBOX: BBox = (-120.60, 46.55, -120.55, 46.59)
DEFAULT_OUTPUTS = (
    Path("artifacts/examples/ndvi-demo.png"),
    Path("docs/images/ndvi-example.png"),
)
DEFAULT_METADATA_OUTPUTS = (
    Path("artifacts/examples/ndvi-demo.json"),
    Path("docs/images/ndvi-example.json"),
)


def build_demo(
    *,
    item_id: str,
    bbox: BBox,
    output_paths: list[Path],
    metadata_paths: list[Path],
) -> None:
    """Read a real Landsat AOI and write its NDVI image and provenance."""
    stac_client = PlanetaryComputerStacClient(
        STAC_API,
        timeout_seconds=20.0,
        max_attempts=3,
    )
    try:
        scene = stac_client.get_item(item_id)
        reader = LandsatRasterReader(PlanetaryComputerSigner(), max_pixels=1_000_000)
        inputs = reader.read(scene.asset_hrefs, bbox)
    finally:
        stac_client.close()

    mask = MaskConfiguration()
    result = calculate_ndvi(
        inputs.red,
        inputs.nir,
        inputs.qa_pixel,
        inputs.qa_radsat,
        configuration=mask,
        source_masks=inputs.source_masks,
    )
    acquisition_date = scene.candidate.acquired_at.date().isoformat()
    for output_path in output_paths:
        NdviService._render_png(result.array, output_path, item_id, acquisition_date)

    metadata = {
        "schema_version": 1,
        "description": "NDVI derived from a real Landsat 9 Collection 2 Level-2 scene.",
        "item_id": item_id,
        "platform": scene.candidate.platform,
        "acquired_at": scene.candidate.acquired_at.isoformat(),
        "scene_cloud_cover_percent": scene.candidate.cloud_cover,
        "collection_id": COLLECTION_ID,
        "stac_item_url": f"{STAC_API}/collections/{COLLECTION_ID}/items/{item_id}",
        "bbox_wgs84": list(bbox),
        "bbox_area_km2": bbox_area_km2(bbox),
        "source_asset_keys": scene.asset_keys,
        "processing": {
            "algorithm": "normalized_difference_vegetation_index",
            "algorithm_version": ALGORITHM_VERSION,
            "reflectance_scale": REFLECTANCE_SCALE,
            "reflectance_offset": REFLECTANCE_OFFSET,
            "qa_pixel_masked_bits": list(QA_PIXEL_REQUIRED_BITS),
            "qa_radsat_masked_bits": [QA_RADSAT_RED_BIT, QA_RADSAT_NIR_BIT],
            "water_masked": mask.exclude_water,
            "cirrus_masked": mask.exclude_cirrus,
            "crs": inputs.crs,
            "raster_shape": list(result.array.shape),
            "raster_transform": list(inputs.transform),
            "processing_bounds": list(inputs.bounds),
        },
        "results": {
            "statistics": result.statistics.model_dump(mode="json"),
            "valid_pixel_count": result.valid_pixel_count,
            "total_pixel_count": result.total_pixel_count,
            "masked_pixel_fraction": result.masked_pixel_fraction,
        },
        "attribution": "Landsat data courtesy of the U.S. Geological Survey.",
    }
    serialized = json.dumps(metadata, indent=2, sort_keys=True) + "\n"
    for metadata_path in metadata_paths:
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.write_text(serialized, encoding="utf-8")

    print(
        f"processed {item_id} ({acquisition_date}); "
        f"valid={result.valid_pixel_count}, "
        f"masked_fraction={result.masked_pixel_fraction:.4f}"
    )
    for output_path in output_paths:
        print(f"wrote {output_path}")
    for metadata_path in metadata_paths:
        print(f"wrote {metadata_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item-id", default=DEFAULT_ITEM_ID)
    parser.add_argument(
        "--bbox",
        nargs=4,
        type=float,
        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
        default=DEFAULT_BBOX,
    )
    parser.add_argument(
        "--output",
        action="append",
        type=Path,
        help="PNG path; repeat for multiple outputs",
    )
    parser.add_argument(
        "--metadata-output",
        action="append",
        type=Path,
        help="JSON provenance path; repeat for multiple outputs",
    )
    args = parser.parse_args()
    build_demo(
        item_id=args.item_id,
        bbox=tuple(args.bbox),  # type: ignore[arg-type]
        output_paths=args.output or list(DEFAULT_OUTPUTS),
        metadata_paths=args.metadata_output or list(DEFAULT_METADATA_OUTPUTS),
    )


if __name__ == "__main__":
    main()
