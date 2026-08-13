# EarthLens data-source register

No external content is committed. A source
must have a verified origin, access method, license/terms, version or retrieval
date, and intended use before its `enabled` flag may be changed in
`data/sources.yaml`.

| Source | Owner | Access | License/terms status | Intended use | Status |
|---|---|---|---|---|---|
| Landsat Collection 2 Level-2 Science Products | USGS | Official HTML | USGS-authored information is U.S. public domain; attribute USGS | Product structure and processing guidance | Approved; enabled |
| Landsat Level-2 scale-factor FAQ | USGS | Official HTML | USGS-authored information is U.S. public domain; attribute USGS | Surface-reflectance scaling and offset | Approved; enabled |
| Landsat Collection 2 QA bands | USGS | Official HTML | USGS-authored information is U.S. public domain; attribute USGS | QA_PIXEL and QA_RADSAT interpretation | Approved; enabled |
| Planetary Computer STAC quickstart | Microsoft | Official HTML/API | Used as linked technical documentation; no redistribution | STAC client and signed-asset guidance | Approved for runtime reference; not ingested |
| Landsat Collection 2 Level-2 STAC assets | USGS data exposed through Microsoft Planetary Computer | Runtime STAC/API access | USGS Landsat data is public domain; retain USGS attribution and per-collection metadata; do not persist signed URLs | Scene search and small-window analysis | Approved for runtime access; not committed |

## Controls

- Downloaded documents, imagery, embeddings, rasters, and model caches are
  ignored by Git.
- Downloaders will store SHA-256 checksums and retrieval timestamps.
- Signed asset URLs are transient and must never be persisted.
- Third-party imagery will not be committed unless redistribution is clearly
  permitted.
- A small derived sample will only be published after its upstream terms and
  attribution requirements are recorded here.

The committed NDVI image is derived by `scripts/real_ndvi_demo.py` from Landsat
9 item `LC09_L2SP_045028_20240718_02_T1` over the WGS84 bbox
`[-120.60, 46.55, -120.55, 46.59]`. The source raster is not committed. The
derived image and its JSON provenance retain USGS attribution under the public
domain terms recorded above.

## Verification record

On 2026-08-10, the three enabled pages were checked against the USGS copyright
FAQ. USGS states that USGS-authored or produced information is in the U.S.
public domain and requests source acknowledgement. The ingestion allow-list is
limited to page text and tables; it does not download or redistribute page
photographs, illustrations, logos, or other potentially third-party media.

Dense document retrieval uses
`sentence-transformers/all-MiniLM-L6-v2` at revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Its model card identifies an
Apache-2.0 license, 384-dimensional output, and semantic-search use. Model files
remain in the local model cache and are not committed.

Reranking uses `cross-encoder/ms-marco-MiniLM-L6-v2` at revision
`233902d25c440f23af6f7d6e94d2946bac0bee0a`. The official model card records an
Apache-2.0 license and documents its cross-encoder ranking use. Model files stay
in the ignored local cache.
