"""Windowed raster reader test using tiny local GeoTIFF assets."""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds

from earthlens.tools.raster import LandsatRasterReader


class IdentitySigner:
    def sign(self, href: str) -> str:
        return href


def write_raster(path: Path, data: np.ndarray) -> None:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype=str(data.dtype),
        crs="EPSG:4326",
        transform=from_bounds(-122.6, 47.5, -122.4, 47.7, data.shape[1], data.shape[0]),
        nodata=0,
    ) as target:
        target.write(data, 1)


def test_reader_reads_only_aoi_and_aligns_required_assets(tmp_path: Path) -> None:
    assets: dict[str, str] = {}
    for name, fill in (("red", 10000), ("nir", 20000), ("qa_pixel", 1), ("qa_radsat", 2)):
        path = tmp_path / f"{name}.tif"
        write_raster(path, np.full((20, 20), fill, dtype=np.uint16))
        assets[name] = str(path)

    result = LandsatRasterReader(IdentitySigner(), max_pixels=100).read(
        assets, (-122.55, 47.55, -122.50, 47.60)
    )
    assert result.red.shape == result.nir.shape == result.qa_pixel.shape == (5, 5)
    assert result.red.size < 20 * 20
    assert np.all(result.red == 10000)
