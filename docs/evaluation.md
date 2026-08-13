# Evaluation methodology

EarthLens publishes its configuration, reviewed inputs, question-level outputs,
aggregate metrics, and failure notes. Tuning decisions are made on the tuning
split and then held fixed for the test split.

## Dataset

The dataset contains 110 reviewed judgments covering factual, procedural,
comparison, ambiguous, and deliberately unanswerable questions. Answerable
questions map to stable source and section labels from the three enabled USGS
documents. The held-out split contains 60 questions: 45 answerable and 15
unanswerable.

`expected_terms` supplies a compact deterministic answer check. It is not an
input to retrieval or generation. The reports preserve source checksums and
chunk identifiers so results remain tied to the evaluated snapshot.

## Retrieval evaluation

Four configurations run against the same corpus and questions:

- BM25 lexical retrieval
- `sentence-transformers/all-MiniLM-L6-v2` dense retrieval
- reciprocal-rank fusion of lexical and dense ranks
- hybrid retrieval followed by
  `cross-encoder/ms-marco-MiniLM-L6-v2` reranking

Answerable questions are scored with Hit Rate@5, mean reciprocal rank, and
nDCG@5. Unanswerable questions are scored by whether the retriever returns any
evidence above its threshold.

| Configuration | Hit Rate@5 | MRR | nDCG@5 | Unanswerable FP rate |
|---|---:|---:|---:|---:|
| BM25 lexical | 1.0000 | 0.9167 | 0.9374 | 1.0000 |
| all-MiniLM-L6-v2 dense | 1.0000 | 0.9185 | 0.9390 | 1.0000 |
| Hybrid RRF | 1.0000 | 0.9037 | 0.9286 | 1.0000 |
| Hybrid RRF + cross-encoder | **1.0000** | **0.9444** | **0.9590** | **0.2667** |

Hybrid plus reranking was selected. Its `-4.5` evidence threshold,
10-candidate depth, and query-focused 256-token passage policy were tuned before
the test run.

## Answer evaluation

Every answer configuration uses the same selected retrieval results. Four
component metrics are reported:

- **Relevance:** reviewed expected-term coverage
- **Groundedness:** whether evidence lines exist verbatim in cited chunks
- **Citation correctness:** whether cited source/section labels are relevant
- **Abstention:** agreement with the reviewed answerable/out-of-scope label

The deterministic rubric and rationale are saved with each output. A
12-question manual spot check covers numeric facts, long QA tables, correct
abstentions, false positives, and rubric edge cases.

Two extractive baselines establish a credential-free comparison:

| Configuration | Relevance | Groundedness | Citation correctness | Abstention |
|---|---:|---:|---:|---:|
| Extractive v1 | 0.4571 | 1.0000 | 0.9333 | 0.9333 |
| Focused extractive v2 | **0.8417** | 1.0000 | 0.9333 | 0.9333 |

The provider-backed comparison evaluates two code-managed grounded prompts with
fallback disabled. Each output records answer text, citations, abstention,
model identity, token use, latency, and failure state.

| Prompt | Relevance | Groundedness | Citation correctness | Abstention | Mean latency | Estimated cost |
|---|---:|---:|---:|---:|---:|---:|
| Grounded v3 | 0.8583 | **0.9833** | 0.9500 | 0.9500 | 5.55 s | $0.3723 |
| Concise v4 | **0.8786** | **0.9833** | **0.9667** | **0.9667** | **4.85 s** | **$0.3387** |

Concise v4 was selected by the predefined relevance-first rule. It recorded 48
valid generations, one output-contract failure, and 11 retrieval-threshold
abstentions before generation. Grounded v3 recorded 49 valid generations, no
contract failure, and the same 11 pre-generation abstentions. Production retains
the output validator and labeled fallback.

Latency averages only provider-invoked questions. Estimated cost uses reported
token counts and the public model price recorded at evaluation time. The
question-level report documents the one output without retained usage and the
preserved `q110` label edge case.

## Deterministic geospatial tools

QA decoding, reflectance scaling, NDVI, geometry, nodata, alignment, and network
behavior are tested against explicit expected results. A pinned synthetic STAC
fixture and small arrays cover the full API path without network access. Live
STAC and COG access are runtime checks rather than default CI dependencies.

## Operational signals

Structured events record request route, status, latency, retrieval method,
evidence count, model/token availability, abstention, fallback state, and tool
outcomes. User feedback is persisted in PostgreSQL and linked to a response or
conversation.

The monitoring API aggregates those persisted records over a validated 1- to
90-day window. The React dashboard renders six views: responses per day,
average latency, tokens per day, answer outcomes, retrieval methods, and
feedback ratings. Endpoint tests verify the window bounds and ensure that
content fields such as questions, answers, prompts, and credentials are absent.
Prefect independently records document-ingestion flow/task states, parameters,
duration, retries, and logs.

See [`evaluation/reports/`](../evaluation/reports/) for published results and
reproduction commands.
