# EarthLens

EarthLens is a geospatial RAG application that answers Landsat questions from
official USGS documentation and performs reproducible NDVI analysis on Landsat
8/9 scenes.

> EarthLens helps users find, analyze, and understand Landsat imagery through a
> single conversational interface, combining source-grounded explanations with
> reproducible geospatial analysis.

Built as a final project for
[LLM Zoomcamp](https://github.com/DataTalksClub/llm-zoomcamp).

## Demo

The React interface combines the documentation assistant, live Landsat search,
NDVI analysis, citations, provenance, feedback, and operational monitoring.
After starting the Compose stack, open <http://localhost:3000>.

### Source-grounded answers

Use **Ask EarthLens** to ask questions about the indexed Landsat documentation.
Each generated answer identifies the model used and includes links to the USGS
evidence that supports it.

<p align="center">
  <img src="docs/images/chat-demo.png" width="1000" alt="EarthLens answering a Landsat surface-reflectance question with a USGS citation">
</p>

### Real Landsat imagery analysis

Use **Explore imagery** to choose an area and date range, search the live STAC
catalog, select a Landsat 8/9 scene, configure quality masks, and calculate
NDVI. The result includes the vegetation image, summary statistics, scene ID,
processing CRS, raster shape, and algorithm version.

<p align="center">
  <img src="docs/images/imagery-demo.png" width="1000" alt="EarthLens showing live Landsat search results and a completed quality-masked NDVI analysis">
</p>

### Example questions

Enter questions such as these in **Ask EarthLens**:

- What scale factor and offset apply to Collection 2 surface reflectance?
- How do I convert a Landsat surface-reflectance pixel value to reflectance?
- Which `QA_PIXEL` bits identify cloud shadow, cloud, cirrus, and snow?
- What is the difference between Landsat Level-1 and Level-2 products?
- What does the `QA_RADSAT` band indicate?
- Which bands are used to calculate NDVI for Landsat 8 and Landsat 9?

The assistant is intentionally scoped to the indexed USGS Landsat guidance. It
should decline unrelated questions or questions that cannot be supported by the
retrieved evidence. Satellite search and NDVI calculation are available from
**Explore imagery** rather than through the chat prompt.

## Problem

Remote-sensing work often separates product documentation, catalog search, and
raster-processing code. Important details such as scale factors, quality-mask
bits, scene identifiers, and processing parameters can be lost between those
steps.

EarthLens brings them together for remote-sensing analysts, geospatial data
scientists, environmental researchers, students, and technical teams:

1. **Documentation assistant:** retrieves official USGS evidence and produces a
   concise answer with validated citations.
2. **Scene discovery:** searches Landsat 8/9 Collection 2 Level-2 scenes through
   Microsoft Planetary Computer STAC.
3. **NDVI analysis:** reads only the requested area, applies reflectance scaling
   and QA masks, and calculates statistics deterministically.
4. **Traceability:** records retrieval traces, model usage, provenance, feedback,
   and privacy-safe operational events.

The LLM never calculates raster values. Documentation answers and numerical
analysis remain separate, testable paths.

## Run EarthLens

The recommended way to run EarthLens is Docker Compose. It starts the database,
Prefect, API, and web interface; you do not need Python, `uv`, Node.js, or the
standalone NDVI script for this path.

### Prerequisites

- Docker with Docker Compose
- An Anthropic API key

### Start the application

```bash
cd ~/dev/earthlens-agentic-rag
cp .env.example .env
# Edit .env and set EARTHLENS_LLM_API_KEY to your Anthropic key.
docker compose up --build -d
```

If Docker reports a permission error, run the Docker commands with `sudo` for
now. To fix this permanently, add your account to the Docker group, then log
out and back in:

```bash
sudo usermod -aG docker $USER
```

The first startup downloads and builds several large dependencies. Wait for the
one-time document-ingestion flow to finish before asking documentation questions:

```bash
docker compose logs -f ingest-docs
```

It is ready when the log ends with `Finished in state Completed()`. Press
`Ctrl+C` to stop following logs; this does not stop EarthLens.

Then open:

- EarthLens web app: <http://localhost:3000>
- Prefect flow dashboard (optional): <http://localhost:4200>
- API documentation (optional): <http://localhost:8000/docs>

Use **Ask EarthLens** for cited Landsat-documentation questions. Use
**Explore imagery** for scene search and NDVI analysis. Use **Monitoring** to
view application activity and feedback.

### Stop and restart

```bash
docker compose down                 # Stop; keep database and caches
docker compose up -d                # Restart existing images
docker compose up --build -d        # Restart after code or dependency changes
docker compose ps                   # Check service status
```

Do not add `--volumes` to `docker compose down` unless you deliberately want to
erase the database, Prefect history, model cache, and generated artifacts.

### Optional developer commands

These commands are only for development, verification, or working on the code;
they are not needed to use the web application.

```bash
uv sync --frozen --extra models --extra orchestration
make check
make ingest-docs-dry-run
```

The standalone NDVI script is also optional. It regenerates the committed
portfolio artifact from one pinned Landsat 9 scene and is useful only when
verifying the geospatial pipeline outside the UI:

```bash
uv run python scripts/real_ndvi_demo.py
```

All settings use the `EARTHLENS_` prefix. See [.env.example](.env.example) for
the complete configuration. Keep real credentials only in the ignored `.env`
file or a deployment secret.

## API usage

Ask a question about the indexed Landsat documentation:

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"What scale factor and offset apply to Collection 2 surface reflectance?"}'
```

Search for scenes over a small WGS84 bounding box:

```bash
curl -X POST http://localhost:8000/api/v1/scenes/search \
  -H 'Content-Type: application/json' \
  -d '{
    "bbox":[-122.55,47.55,-122.50,47.59],
    "start_date":"2024-07-01",
    "end_date":"2024-08-01",
    "max_cloud_cover":20,
    "limit":3
  }'
```

Use an item ID from the search response for NDVI analysis:

```bash
curl -X POST http://localhost:8000/api/v1/analysis/ndvi \
  -H 'Content-Type: application/json' \
  -d '{
    "item_id":"LC09_L2SP_047027_20240716_02_T1",
    "bbox":[-122.55,47.55,-122.50,47.59],
    "mask":{"exclude_water":false,"exclude_cirrus":false}
  }'
```

Submit feedback using the `response_id` returned by chat:

```bash
curl -X POST http://localhost:8000/api/v1/feedback \
  -H 'Content-Type: application/json' \
  -d '{
    "response_id":"3f34d211-4ed6-48f4-af25-7631784b7cf0",
    "rating":1,
    "comment":"Useful cited explanation."
  }'
```

Read the same privacy-safe aggregates shown on the Monitoring page:

```bash
curl 'http://localhost:8000/api/v1/monitoring/summary?days=14'
```

The `days` window must be between 1 and 90. The response contains aggregate
counts and time series only; it does not expose questions, answers, prompts, or
credentials.

## Evaluation

The reviewed dataset contains 110 question/relevance judgments. Its held-out
test split has 60 questions: 45 answerable and 15 deliberately out of scope.

### Retrieval evaluation

All configurations were evaluated against the same source snapshot and test
split.

| Retrieval configuration | Hit Rate@5 | MRR | nDCG@5 | Unanswerable FP rate |
|---|---:|---:|---:|---:|
| BM25 lexical | 1.0000 | 0.9167 | 0.9374 | 1.0000 |
| all-MiniLM-L6-v2 dense | 1.0000 | 0.9185 | 0.9390 | 1.0000 |
| Hybrid RRF | 1.0000 | 0.9037 | 0.9286 | 1.0000 |
| Hybrid RRF + cross-encoder | **1.0000** | **0.9444** | **0.9590** | **0.2667** |

Hybrid retrieval followed by cross-encoder reranking was selected because it
had the best held-out MRR and nDCG and was the only approach that rejected any
out-of-scope questions.

### RAG evaluation

Two grounded prompts were evaluated with Anthropic Claude Sonnet 4.6 on the
same 60-question split, with extractive fallback disabled.

| Grounded prompt | Relevance | Groundedness | Citation correctness | Abstention | Mean latency | Estimated cost |
|---|---:|---:|---:|---:|---:|---:|
| Grounded v3 | 0.8583 | **0.9833** | 0.9500 | 0.9500 | 5.55 s | $0.3723 |
| Concise v4 | **0.8786** | **0.9833** | **0.9667** | **0.9667** | **4.85 s** | **$0.3387** |

Concise v4 was selected. It produced one invalid citation-bearing abstention;
the production validator rejects that output and uses a clearly labeled
extractive fallback. Eleven questions per prompt abstained before a paid model
call because no retrieved evidence passed the frozen threshold.

Raw question-level outputs, metric definitions, manual checks, and reproduction
commands are in [the evaluation report](evaluation/reports/README.md) and
[evaluation methodology](docs/evaluation.md).

```bash
make evaluate          # retrieval configurations
make evaluate-answers  # deterministic answer baselines
make evaluate-llm      # grounded prompts; uses the configured provider key
```

## Architecture

```mermaid
flowchart LR
    User[User] --> UI[React + Vite interface]
    UI --> API[FastAPI /api/v1]
    UI --> Monitor[Six-chart monitoring dashboard]
    Monitor --> API
    API --> RAG[Documentation RAG]
    RAG --> Search[BM25 + dense + RRF + reranker]
    Search --> LLM[Anthropic or OpenAI]
    LLM --> Answer[Cited answer or abstention]
    API --> STAC[Planetary Computer STAC]
    STAC --> NDVI[Windowed bands + QA masks + NDVI]
    API --> DB[(PostgreSQL + pgvector)]
    Prefect[Prefect ingestion flow] --> DB
    Prefect --> Sources[Allow-listed USGS sources]
    Answer --> DB
    NDVI --> Artifact[Statistics + provenance + PNG]
```

The application validates every generated citation marker against retrieved
evidence. Raster analysis uses NumPy and Rasterio, signs asset URLs only when
reading data, and returns stable provenance instead of signed URLs.

See [architecture.md](docs/architecture.md) and
[geospatial-methodology.md](docs/geospatial-methodology.md) for implementation
details.

## Ingestion pipeline

The `ingest-docs` Compose service runs the named
`earthlens-document-ingestion` Prefect flow. It downloads only allow-listed
USGS sources, parses and chunks them, creates pinned dense embeddings, and
transactionally persists changed documents. The task retries transient failures
twice with increasing delay.

Prefect records flow and task states, duration, parameters, retries, and logs at
<http://localhost:4200>. PostgreSQL content checksums provide idempotency: run
the command twice and the second run reports three unchanged documents and zero
inserts.

```bash
docker compose run --rm ingest-docs
```

The lower-level `earthlens-ingest-docs` console command remains available for
focused debugging, while the documented production path uses Prefect.

## Monitoring

PostgreSQL stores conversations, responses, complete retrieval traces, token
usage, model identity, and user feedback. Structured logs record request
latency, route/status, evidence count, model invocation, fallback state,
abstention, and geospatial tool outcomes. Prompts, request bodies, credentials,
database URLs, and signed asset URLs are excluded from logs.

The **Monitoring** page reads privacy-safe aggregates from
`GET /api/v1/monitoring/summary`. It provides six charts: daily response volume,
daily average latency, daily token usage, answer outcomes, retrieval methods,
and feedback ratings. The window can be changed from 7 to 90 days. Thumbs-up
and thumbs-down controls below every generated answer persist feedback linked
to that response.

<p align="center">
  <img src="docs/images/monitoring-demo.png" width="1000" alt="EarthLens monitoring dashboard with six operational charts">
</p>

## Evaluation-criteria mapping

This table maps the implementation directly to the course's peer-review
criteria. Scores are the expected rubric outcome, subject to peer review.

| Criterion | Evidence | Expected |
|---|---|---:|
| Problem description | [Problem](#problem), target users, and separated documentation/analysis paths | 2/2 |
| Retrieval flow | PostgreSQL/pgvector knowledge base, hybrid retrieval, Claude generation, validated citations | 2/2 |
| Retrieval evaluation | Four held-out configurations; best MRR/nDCG configuration selected | 2/2 |
| LLM evaluation | Two grounded prompts evaluated; concise v4 selected | 2/2 |
| Interface | React application plus documented FastAPI endpoints | 2/2 |
| Ingestion pipeline | Prefect flow with task state tracking, retries, logs, and checksum idempotency | 2/2 |
| Monitoring | Response feedback plus dashboard with six charts | 2/2 |
| Containerization | PostgreSQL, Prefect, migrations, API, ingestion, and UI in Compose | 2/2 |
| Reproducibility | Locked Python/npm versions, public source registry, Compose quickstart, tests | 2/2 |
| Best practice: hybrid search | BM25 + dense retrieval combined with reciprocal-rank fusion | +1 |
| Best practice: reranking | Pinned cross-encoder reranks fused candidates | +1 |

Expected core score: **18/18**, plus **2 best-practice points**. Query rewriting
and cloud deployment are intentionally not claimed.

## Decisions and trade-offs

- **Hybrid search over one retriever:** BM25 preserves exact technical matches,
  dense retrieval handles paraphrases, and reciprocal-rank fusion combines the
  two without fragile score calibration. A cross-encoder improves final ranking
  but adds CPU latency.
- **Provider abstraction:** Anthropic is the evaluated default, while the same
  domain flow can use OpenAI. Provider-specific SDK objects stay outside the
  application logic.
- **PostgreSQL with pgvector:** one transactional store supports text search,
  embeddings, traces, responses, and feedback. This simplifies local operation
  at the cost of coupling the application to PostgreSQL extensions.
- **Deterministic raster tools:** the LLM explains documentation but never
  performs NDVI arithmetic. This creates a stricter boundary and makes numerical
  behavior reproducible.
- **React interface over server-side credentials:** the browser uses only
  same-origin API routes proxied by Vite or Nginx. LLM credentials remain in the
  backend environment and are never bundled into frontend code.

Architecture decisions are recorded in [docs/adr](docs/adr).

## Project structure

```text
src/earthlens/
  agents/          # cited answer composition and validation
  api/             # FastAPI routes and dependency wiring
  db/              # PostgreSQL stores and table definitions
  evaluation/      # retrieval and answer evaluation CLIs
  ingestion/       # document processing and Prefect orchestration flow
  llm/             # Anthropic and OpenAI provider adapters
  observability/   # structured logging and request middleware
  retrieval/       # BM25, dense, RRF, and cross-encoder retrieval
  tools/           # STAC, raster reading, QA masking, and NDVI
evaluation/
  ground_truth/    # reviewed retrieval judgments
  reports/         # published aggregate and question-level results
migrations/        # Alembic database migrations
scripts/           # reproducible real-scene demonstration utility
tests/             # unit and integration tests
ui/                # React, Vite, and Nginx web interface
docker-compose.yml
Dockerfile
Makefile
```

## Testing

```bash
make format
make check
make compose-config
docker build --tag earthlens-api:local .
docker build --tag earthlens-ui:local ui
```

`make check` runs formatting checks, Ruff, strict MyPy, and the offline test
suite. Tests use fake model providers, a pinned STAC fixture, and small
deterministic arrays, so the default CI job requires neither a paid API call nor
live STAC access. The README demo is a separate live-data reproduction path.

## Data sources

EarthLens ingests three USGS-authored Landsat documentation pages. Satellite
assets are discovered at runtime through Microsoft Planetary Computer STAC and
only the requested raster windows are read. No third-party documents or source
rasters are committed.

Source ownership, terms, model revisions, and attribution are recorded in
[DATA_SOURCES.md](DATA_SOURCES.md) and [data/sources.yaml](data/sources.yaml).

## Limitations

- Chat requires network access and a valid provider API key. Provider or output
  failures return a labeled extractive fallback when enabled.
- Four of 15 held-out out-of-scope questions still produced retrieval evidence;
  users should inspect citations and limitations.
- NDVI supports one Landsat 8/9 Collection 2 Level-2 scene, one WGS84 bounding
  box up to 25 km², and at most one year of scene search.
- Scene cloud cover applies to the full scene; EarthLens reports the separately
  calculated masked fraction for the requested area.
- The application has no authentication and is intended as a course-scale
  demonstration, not a production remote-sensing service.

## License

Project code is available under the [MIT License](LICENSE). Third-party data and
models retain the terms recorded in [DATA_SOURCES.md](DATA_SOURCES.md).
