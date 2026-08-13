# Geospatial methodology specification

This document records the deterministic methodology used by the NDVI endpoint.

## Input constraints

- Geometry input must be WGS84.
- Coordinate order is `[longitude, latitude]`.
- Geometry validity and bounds are checked before network access.
- Antimeridian-crossing geometries require explicit future handling and are
  rejected by the MVP until tested.
- The default maximum AOI is 25 square kilometers.
- Date ranges, candidate counts, retries, and timeouts are bounded.

## Landsat processing contract

The NDVI tool selects red, near-infrared, QA_PIXEL, and QA_RADSAT assets
using tested Landsat 8/9 STAC asset aliases. It reads only intersecting COG
windows, preserves CRS and transforms, applies the documented Collection 2 scale
and offset, and then mask documented invalid conditions before calculating
NDVI with safe division.

Mask decisions, scale/offset values, source item IDs, acquisition timestamp,
AOI, algorithm version, and output statistics are included in provenance.
Scene-level cloud cover is presented as a search filter, not confused with
the pixel-level masked fraction computed for the AOI.

## Implemented quality mask

`QA_PIXEL` bits 0 (fill), 1 (dilated cloud), 3 (cloud), 4 (cloud shadow), and
5 (snow) are always masked. Cirrus bit 2 is optionally masked. Water bit 7 is
preserved by default and masked only when `exclude_water=true`. `QA_RADSAT`
bits 3 and 4 mask red-band and NIR-band saturation for Landsat 8/9.

Surface reflectance uses `DN * 0.0000275 - 0.2` before NDVI. DN fill, raster
nodata, non-finite values, zero/near-zero denominators, and values outside the
valid NDVI range are excluded. An all-masked AOI returns HTTP 422 rather than
invented statistics.

## Validation coverage

- Explicit QA bit-pattern tests
- Documented numerical scale/offset examples
- Synthetic-array NDVI results
- Nodata, zero denominator, all-masked, and alignment cases
- Invalid geometry, coordinate order, CRS, and network failure cases
- A pinned mocked STAC fixture for credential-free CI
