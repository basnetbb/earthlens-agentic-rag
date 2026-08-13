# Operator scripts

Production ingestion and evaluation commands live in importable package
modules and are exposed as console scripts through `pyproject.toml`. This
directory is reserved for standalone operator/demo utilities. Scripts must
validate configuration, return non-zero on failure, and never embed
credentials.

Production document ingestion runs through `earthlens-prefect-ingest`, which
submits the `earthlens-document-ingestion` flow to the Compose-hosted Prefect
server. `earthlens-ingest-docs` remains the lower-level pipeline command for
focused debugging and tests.

`real_ndvi_demo.py` generates the portfolio example from a pinned Landsat 9
Collection 2 Level-2 scene. It reads a small AOI through Planetary Computer,
writes an NDVI PNG, and records scene, asset, processing, and result provenance
in JSON. It requires network access but no LLM credential.
