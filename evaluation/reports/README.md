# Evaluation results

The published reports use the reviewed 110-question dataset in
`evaluation/ground_truth/document-retrieval.csv`. The held-out test split has 60
questions: 45 answerable and 15 deliberately outside the indexed source scope.
Stable source and section labels define relevance; each JSON artifact also
records the observed content checksum, chunk identifiers, model revisions, and
configuration used for its run.

## Retrieval comparison

| Configuration | Hit Rate@5 | MRR | nDCG@5 | Unanswerable FP rate |
|---|---:|---:|---:|---:|
| BM25 lexical | 1.0000 | 0.9167 | 0.9374 | 1.0000 |
| all-MiniLM-L6-v2 dense | 1.0000 | 0.9185 | 0.9390 | 1.0000 |
| Hybrid RRF | 1.0000 | 0.9037 | 0.9286 | 1.0000 |
| Hybrid RRF + cross-encoder | **1.0000** | **0.9444** | **0.9590** | **0.2667** |

The selected retrieval path is hybrid RRF followed by the pinned
`cross-encoder/ms-marco-MiniLM-L6-v2`. RRF uses 20 lexical and dense candidates
with `k=60`; the cross-encoder reranks the top 10 query-focused windows using a
256-token limit. Its raw relevance threshold of `-4.5` was frozen on the tuning
split. Cross-encoder logits are ranking signals, not probabilities.

Question-level reports are in [`retrieval/`](retrieval/).

## Deterministic answer baselines

Both baselines use the selected retrieval output for the same 60 questions.
They are credential-free behavior checks and are not presented as generative
LLM results.

| Configuration | Relevance | Groundedness | Citation correctness | Abstention |
|---|---:|---:|---:|---:|
| Extractive v1 | 0.4571 | 1.0000 | 0.9333 | 0.9333 |
| Focused extractive v2 | **0.8417** | 1.0000 | 0.9333 | 0.9333 |

The rubric checks reviewed expected-term coverage, verbatim evidence lines,
relevant source/section citations, and answer/abstention behavior. The manual
12-question review covers numeric facts, long QA tables, correct abstentions,
false positives, and rubric edge cases.

## Provider-backed answer comparison

Anthropic Claude Sonnet 4.6 was evaluated with fallback disabled on 2026-08-11.

| Prompt | Relevance | Groundedness | Citation correctness | Abstention | Valid | Failures | Mean latency | Estimated cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `document-answer-grounded-v3` | 0.8583 | **0.9833** | 0.9500 | 0.9500 | 49 | 0 | 5.55 s | $0.3723 |
| `document-answer-grounded-concise-v4` | **0.8786** | **0.9833** | **0.9667** | **0.9667** | 48 | 1 | **4.85 s** | **$0.3387** |

Concise v4 was selected under the predefined relevance-first rule. Its one
invalid response cited evidence while abstaining; production validation rejects
that output. Eleven questions in each configuration stopped at the retrieval
threshold before generation and incurred no provider tokens.

The held-out `q110` label was preserved after manual review found that a
qualified answer could also be defended. Both prompts are therefore scored
against the original label rather than changing the dataset after seeing the
results.

Latency averages provider-invoked questions. Cost uses the public 2026-08-11
Claude Sonnet 4.6 rates of $3 per million input tokens and $15 per million output
tokens. The concise estimate excludes its invalid response because that run did
not retain token usage after validation failed.

Question-level answer artifacts are in [`answers/`](answers/).

## Reproduce the evaluations

```bash
make setup-models
make evaluate
make evaluate-answers
make evaluate-llm
```

The LLM comparison requires a configured provider key. Generated scratch
reports are written to `evaluation/reports/generated/` and remain ignored until
they have been reviewed for publication.
