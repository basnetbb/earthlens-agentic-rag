# ADR-0003: Reciprocal Rank Fusion for hybrid retrieval

- Status: Accepted
- Date: 2026-08-10

## Context

Lexical and dense retrieval scores have different scales. Raw-score averaging
would require fragile calibration and make traces harder to interpret.

## Decision

Fuse independently ranked lexical and dense candidates with Reciprocal Rank
Fusion (RRF). Persist each component rank and score, the RRF constant, the fused
rank, and later reranker output. Tune configuration only on the tuning split and
select the final path on held-out results.

## Consequences

- Fusion is deterministic, transparent, and insensitive to raw score scale.
- The RRF constant and candidate depths become versioned evaluation parameters.
- A different fusion method remains possible if held-out evaluation supports it.

## Evaluation outcome

RRF followed by the pinned cross-encoder is selected. On 60 held-out questions
it achieved the best MRR and nDCG@5 and reduced the unanswerable false-positive
rate from 1.0 to 0.2667. The raw-score threshold and query-focused passage
window were tuned only on the tuning split.
