"""Pure Landsat 8/9 Collection 2 Level-2 NDVI operations."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from earthlens.schemas.geospatial import MaskConfiguration, NdviStatistics

REFLECTANCE_SCALE = 0.0000275
REFLECTANCE_OFFSET = -0.2
QA_PIXEL_REQUIRED_BITS = (0, 1, 3, 4, 5)
QA_PIXEL_CIRRUS_BIT = 2
QA_PIXEL_WATER_BIT = 7
QA_RADSAT_RED_BIT = 3
QA_RADSAT_NIR_BIT = 4
ALGORITHM_VERSION = "landsat-c2-l2-ndvi-v1"


class AllPixelsMaskedError(ValueError):
    """The AOI has no valid pixels after quality masking."""


@dataclass(frozen=True)
class NdviResult:
    array: np.ma.MaskedArray
    statistics: NdviStatistics
    valid_pixel_count: int
    total_pixel_count: int
    masked_pixel_fraction: float


def scale_surface_reflectance(digital_numbers: NDArray[np.generic]) -> NDArray[np.float64]:
    """Apply the Landsat Collection 2 surface-reflectance scale and offset."""
    return digital_numbers.astype(np.float64) * REFLECTANCE_SCALE + REFLECTANCE_OFFSET


def qa_pixel_mask(
    qa_pixel: NDArray[np.generic], configuration: MaskConfiguration
) -> NDArray[np.bool_]:
    """Return True for pixels excluded by configured QA_PIXEL flags."""
    qa = qa_pixel.astype(np.uint16)
    bits = list(QA_PIXEL_REQUIRED_BITS)
    if configuration.exclude_cirrus:
        bits.append(QA_PIXEL_CIRRUS_BIT)
    if configuration.exclude_water:
        bits.append(QA_PIXEL_WATER_BIT)
    mask = np.zeros(qa.shape, dtype=np.bool_)
    for bit in bits:
        mask |= (qa & (1 << bit)) != 0
    return mask


def qa_radsat_mask(qa_radsat: NDArray[np.generic]) -> NDArray[np.bool_]:
    """Mask saturation in the Landsat 8/9 red (B4) or NIR (B5) band."""
    qa = qa_radsat.astype(np.uint16)
    relevant = (1 << QA_RADSAT_RED_BIT) | (1 << QA_RADSAT_NIR_BIT)
    return np.asarray((qa & relevant) != 0, dtype=np.bool_)


def calculate_ndvi(
    red_dn: NDArray[np.generic],
    nir_dn: NDArray[np.generic],
    qa_pixel: NDArray[np.generic],
    qa_radsat: NDArray[np.generic],
    *,
    configuration: MaskConfiguration,
    source_masks: tuple[NDArray[np.bool_], ...] = (),
) -> NdviResult:
    """Calculate deterministic masked NDVI and summary statistics."""
    shapes = {array.shape for array in (red_dn, nir_dn, qa_pixel, qa_radsat, *source_masks)}
    if len(shapes) != 1:
        raise ValueError("Landsat input arrays are not aligned")

    red = scale_surface_reflectance(red_dn)
    nir = scale_surface_reflectance(nir_dn)
    denominator = nir + red
    mask = qa_pixel_mask(qa_pixel, configuration) | qa_radsat_mask(qa_radsat)
    mask |= red_dn == 0
    mask |= nir_dn == 0
    mask |= ~np.isfinite(red) | ~np.isfinite(nir)
    mask |= np.isclose(denominator, 0.0, atol=1e-12)
    for source_mask in source_masks:
        mask |= source_mask

    ndvi = np.ma.array((nir - red) / np.where(mask, 1.0, denominator), mask=mask)
    ndvi = np.ma.masked_outside(ndvi, -1.0, 1.0)
    values = ndvi.compressed()
    if values.size == 0:
        raise AllPixelsMaskedError("AOI has no valid pixels after Landsat quality masking")

    total = int(ndvi.size)
    valid = int(values.size)
    statistics = NdviStatistics(
        mean=float(np.mean(values)),
        median=float(np.median(values)),
        standard_deviation=float(np.std(values)),
        minimum=float(np.min(values)),
        maximum=float(np.max(values)),
        percentile_05=float(np.percentile(values, 5)),
        percentile_95=float(np.percentile(values, 95)),
    )
    return NdviResult(
        array=ndvi,
        statistics=statistics,
        valid_pixel_count=valid,
        total_pixel_count=total,
        masked_pixel_fraction=(total - valid) / total,
    )
