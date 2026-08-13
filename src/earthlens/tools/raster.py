"""Windowed, aligned COG reading for the supported Landsat NDVI tool."""

from dataclasses import dataclass
from typing import Protocol

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds

from earthlens.schemas.geospatial import BBox


class RasterReadError(RuntimeError):
    """An asset could not be read or aligned safely."""


class RasterLimitError(RasterReadError):
    """The requested raster window exceeds configured safety limits."""


class AssetSigner(Protocol):
    def sign(self, href: str) -> str: ...


class PlanetaryComputerSigner:
    def sign(self, href: str) -> str:
        """Sign one asset immediately before access; callers never persist the result."""
        import planetary_computer

        return str(planetary_computer.sign_url(href))


@dataclass(frozen=True)
class RasterInputs:
    red: NDArray[np.generic]
    nir: NDArray[np.generic]
    qa_pixel: NDArray[np.generic]
    qa_radsat: NDArray[np.generic]
    source_masks: tuple[NDArray[np.bool_], ...]
    bounds: tuple[float, float, float, float]
    crs: str
    transform: tuple[float, float, float, float, float, float]


class LandsatRasterReader:
    """Read only the AOI window and align all bands to the red-band grid."""

    def __init__(self, signer: AssetSigner, *, max_pixels: int) -> None:
        self.signer = signer
        self.max_pixels = max_pixels

    def read(self, asset_hrefs: dict[str, str], bbox: BBox) -> RasterInputs:
        missing = sorted({"red", "nir", "qa_pixel", "qa_radsat"} - asset_hrefs.keys())
        if missing:
            raise RasterReadError(f"scene is missing required assets: {', '.join(missing)}")
        signed = {name: self.signer.sign(href) for name, href in asset_hrefs.items()}
        try:
            with (
                rasterio.Env(
                    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                    GDAL_HTTP_CONNECTTIMEOUT="10",
                    GDAL_HTTP_TIMEOUT="30",
                    GDAL_HTTP_MAX_RETRY="2",
                    GDAL_HTTP_RETRY_DELAY="1",
                ),
                rasterio.open(signed["red"]) as red_source,
            ):
                if red_source.crs is None:
                    raise RasterReadError("red asset has no coordinate reference system")
                projected_bbox = transform_bounds(
                    "EPSG:4326", red_source.crs, *bbox, densify_pts=21
                )
                raw_window = from_bounds(*projected_bbox, transform=red_source.transform)
                window = raw_window.round_offsets().round_lengths()
                window = window.intersection(Window(0, 0, red_source.width, red_source.height))
                width, height = int(window.width), int(window.height)
                if width <= 0 or height <= 0:
                    raise RasterReadError("AOI does not overlap the selected scene")
                if width * height > self.max_pixels:
                    raise RasterLimitError("AOI raster window exceeds the configured pixel limit")
                transform = red_source.window_transform(window)
                red = red_source.read(1, window=window, masked=True)
                target = {
                    "crs": red_source.crs,
                    "transform": transform,
                    "width": width,
                    "height": height,
                }
                nir = self._read_aligned(signed["nir"], target, Resampling.bilinear)
                qa_pixel = self._read_aligned(signed["qa_pixel"], target, Resampling.nearest)
                qa_radsat = self._read_aligned(signed["qa_radsat"], target, Resampling.nearest)
                masks = (
                    np.ma.getmaskarray(red),
                    np.ma.getmaskarray(nir),
                    np.ma.getmaskarray(qa_pixel),
                    np.ma.getmaskarray(qa_radsat),
                )
                return RasterInputs(
                    red=np.asarray(red.data),
                    nir=np.asarray(nir.data),
                    qa_pixel=np.asarray(qa_pixel.data),
                    qa_radsat=np.asarray(qa_radsat.data),
                    source_masks=masks,
                    bounds=(
                        float(projected_bbox[0]),
                        float(projected_bbox[1]),
                        float(projected_bbox[2]),
                        float(projected_bbox[3]),
                    ),
                    crs=str(red_source.crs),
                    transform=(
                        float(transform.a),
                        float(transform.b),
                        float(transform.c),
                        float(transform.d),
                        float(transform.e),
                        float(transform.f),
                    ),
                )
        except RasterReadError:
            raise
        except (rasterio.errors.RasterioError, ValueError) as exc:
            raise RasterReadError("failed to read or align Landsat raster assets") from exc

    @staticmethod
    def _read_aligned(
        href: str, target: dict[str, object], resampling: Resampling
    ) -> np.ma.MaskedArray:
        with (
            rasterio.open(href) as source,
            WarpedVRT(source, **target, resampling=resampling) as vrt,
        ):
            return np.ma.asarray(vrt.read(1, masked=True))
