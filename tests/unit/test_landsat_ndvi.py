"""Known-array tests for Landsat scaling, QA decoding, NDVI, and statistics."""

import numpy as np
import pytest

from earthlens.schemas.geospatial import MaskConfiguration
from earthlens.tools.landsat import (
    AllPixelsMaskedError,
    calculate_ndvi,
    qa_pixel_mask,
    qa_radsat_mask,
    scale_surface_reflectance,
)


def test_reflectance_scaling_and_offset() -> None:
    result = scale_surface_reflectance(np.array([0, 10000, 20000], dtype=np.uint16))
    np.testing.assert_allclose(result, [-0.2, 0.075, 0.35])


def test_qa_pixel_required_bits_and_optional_water_cirrus() -> None:
    qa = np.array([0, 1 << 0, 1 << 1, 1 << 2, 1 << 3, 1 << 4, 1 << 5, 1 << 7])
    default = qa_pixel_mask(qa, MaskConfiguration())
    assert default.tolist() == [False, True, True, False, True, True, True, False]
    strict = qa_pixel_mask(qa, MaskConfiguration(exclude_water=True, exclude_cirrus=True))
    assert strict.tolist() == [False, True, True, True, True, True, True, True]


def test_qa_radsat_masks_only_red_and_nir_saturation() -> None:
    qa = np.array([0, 1 << 2, 1 << 3, 1 << 4, 1 << 5], dtype=np.uint16)
    assert qa_radsat_mask(qa).tolist() == [False, False, True, True, False]


def test_known_ndvi_masks_fill_cloud_saturation_nodata_and_zero_denominator() -> None:
    red = np.array([[10000, 0, 10000], [10000, 10000, 10000]], dtype=np.uint16)
    nir = np.array([[20000, 20000, 10000], [20000, 20000, 20000]], dtype=np.uint16)
    qa_pixel = np.array([[0, 0, 0], [1 << 3, 0, 0]], dtype=np.uint16)
    qa_radsat = np.array([[0, 0, 0], [0, 1 << 4, 0]], dtype=np.uint16)
    source_mask = np.array([[False, False, False], [False, False, True]])
    result = calculate_ndvi(
        red,
        nir,
        qa_pixel,
        qa_radsat,
        configuration=MaskConfiguration(),
        source_masks=(source_mask,),
    )
    assert result.valid_pixel_count == 2
    assert result.total_pixel_count == 6
    assert result.masked_pixel_fraction == pytest.approx(4 / 6)
    assert result.statistics.minimum == pytest.approx(0.0)
    assert result.statistics.maximum == pytest.approx(0.6470588235)
    assert result.statistics.mean == pytest.approx(0.3235294117)


def test_all_masked_aoi_is_explicit() -> None:
    data = np.full((2, 2), 10000, dtype=np.uint16)
    cloudy = np.full((2, 2), 1 << 3, dtype=np.uint16)
    with pytest.raises(AllPixelsMaskedError):
        calculate_ndvi(
            data,
            data,
            cloudy,
            np.zeros_like(data),
            configuration=MaskConfiguration(),
        )


def test_zero_denominator_is_masked() -> None:
    zero_reflectance_dn = 0.2 / 0.0000275
    red = np.array([zero_reflectance_dn, 10000.0])
    nir = np.array([zero_reflectance_dn, 20000.0])
    result = calculate_ndvi(
        red,
        nir,
        np.zeros(2, dtype=np.uint16),
        np.zeros(2, dtype=np.uint16),
        configuration=MaskConfiguration(),
    )
    assert result.valid_pixel_count == 1
    assert result.array.mask.tolist() == [True, False]
