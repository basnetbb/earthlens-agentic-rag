# EarthLens architecture

EarthLens separates evidence retrieval, deterministic computation, persistence,
and observability so each can be tested and replaced. External content is
untrusted evidence, never executable instruction. The LLM boundary must never
perform numerical raster computation.

## Component boundaries

| Component | Responsibility | Must not do |
|---|---|---|
| React UI | Chat, scene-search, NDVI, monitoring, provenance, and feedback workflows | Receive credentials or perform retrieval/raster processing |
| FastAPI | Versioned schemas, validation, dependency wiring, OpenAPI | Embed provider or raster math in routes |
| Document RAG | Retrieve, rerank, generate, validate citations, and abstain | Treat retrieved text as instructions |
| LLM adapter | Call the configured provider API and normalize text/model/token metadata | Calculate raster values or expose SDK objects |
| STAC client | Constrained Landsat search and normalized metadata | Persist or expose signed URLs |
| Raster/NDVI tools | Window reads, alignment, QA, calculation, provenance | Delegate arithmetic to an LLM |
| PostgreSQL | Content, embeddings, traces, conversations, responses, feedback | Store secrets or signed asset URLs |
| Prefect | Track ingestion flow/task states, retries, duration, parameters, and logs | Replace checksum idempotency or own application data |
| Structured logs | Route/status/latency/retrieval/model/tool outcome fields | Log prompts, credentials, URLs, or request bodies |

## Documentation request

```text
React UI (Nginx proxy)
  -> POST /api/v1/chat
  -> load active pgvector-backed chunks
  -> BM25 + dense candidates
  -> reciprocal-rank fusion
  -> cross-encoder reranking and evidence threshold
  -> versioned grounded prompt through the provider-neutral LLM adapter
  -> validate generated JSON and exact citation-number mapping
  -> provider-backed answer, abstention, or labeled extractive fallback
  -> persist response, model/token usage, and retrieval trace
```

Embedders and rerankers are pinned, process-cached CPU adapters. Grounded answer
generation uses an environment-configured provider adapter. Anthropic Messages
is the evaluated default; OpenAI Responses remains available. Both request a
strict JSON Schema, and the composer independently checks that every returned
citation marker maps to available evidence. Tests inject deterministic fake
providers, so CI needs no API key or paid call.

## Analysis request

```text
POST /api/v1/scenes/search
  -> validate bbox/date/cloud/limit
  -> replaceable STAC client with timeout and retries
  -> normalized stable scene metadata

POST /api/v1/analysis/ndvi
  -> validate bbox and one item ID
  -> fetch item and sign required assets just in time
  -> read and align only AOI windows
  -> scale red/NIR and decode QA_PIXEL + QA_RADSAT
  -> deterministic NDVI and statistics
  -> PNG + stable asset keys + provenance + limitations
```

Generated PNGs live below the ignored artifact directory and are served under
`/artifacts`. They are derived products, not source rasters.

## Ingestion flow

```text
docker compose run --rm ingest-docs
  -> submit earthlens-document-ingestion to Prefect
  -> download allow-listed USGS pages with HTTP retry and local cache
  -> parse sections and create stable overlapping chunks
  -> calculate pinned 384-dimensional embeddings
  -> transactionally insert changed documents into PostgreSQL
  -> report inserted or checksum-unchanged documents
```

The Prefect task has two orchestration retries with increasing delay. The
downloader retains its own bounded HTTP retry policy, and PostgreSQL checksums
make a successfully repeated run a no-op.

## Compose topology

PostgreSQL, Prefect, FastAPI, and Nginx/React are long-running services.
Alembic migration and document ingestion are one-shot services. The migration,
API, and ingestion services use one shared backend image; ingestion also mounts
the shared document/model cache. Prefect stores execution metadata in its own
persistent volume and application data remains in PostgreSQL.

## Persistence and observability

Alembic owns the PostgreSQL schema. Content changes are checksum-aware;
conversations, responses, retrieval events, and feedback retain stable UUIDs.
Feedback may reference either a response or a conversation and is enforced by
foreign keys and database check constraints.

`GET /api/v1/monitoring/summary` aggregates response volume, latency, token
usage, answer outcomes, model usage, retrieval methods, and feedback over a
bounded time window. The React monitoring page presents six charts and never
receives questions, answers, prompts, credentials, or signed URLs.

```text
React Monitoring view
  -> GET /api/v1/monitoring/summary?days=14
  -> validate a 1- to 90-day window
  -> aggregate responses, retrieval events, and feedback in PostgreSQL
  -> return headline metrics, daily series, and categorical counts
  -> render six charts without exposing stored user content
```

The request middleware emits path, HTTP status, latency, request ID, and a broad
error category. The chat path adds retrieval method, evidence count, answer
model, token fields, invocation/fallback status, LLM error category, and
abstention. Geospatial routes add
tool name, status, latency, and error category. Bodies, query text, credentials,
database URLs, asset URLs, and signed tokens are excluded from logs.
