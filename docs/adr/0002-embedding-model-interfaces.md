# ADR-0002: Replaceable CPU-compatible document embeddings

- Status: Accepted
- Date: 2026-08-10

## Context

Embedding-model downloads are large, hardware support varies, and evaluation
may justify a domain-specific document model later.

## Decision

Define a replaceable document embedder protocol. Document retrieval uses
`sentence-transformers/all-MiniLM-L6-v2` at immutable revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, producing normalized
384-dimensional vectors. The dependency is an optional `models` extra so core
tests and lexical retrieval remain lightweight and credential-free.

## Consequences

- Model replacement does not change route or repository contracts.
- Embeddings from incompatible configurations cannot silently share an index.
- Initial setup may be slower on CPU but remains accessible without CUDA.
