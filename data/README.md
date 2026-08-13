# Data workspace

`sources.yaml` is the source-of-truth registry. Candidate sources remain
disabled until their terms are verified and recorded in `DATA_SOURCES.md`.

Enabled sources are processed by the `earthlens-document-ingestion` Prefect
flow. The flow downloads, parses, chunks, embeds, and transactionally persists
documents. Source checksums make repeated runs idempotent.

Runtime downloads belong in ignored directories such as `data/cache/`,
`data/downloads/`, and `data/images/`. Do not commit third-party imagery,
prebuilt embeddings, signed asset URLs, or large derived rasters.
