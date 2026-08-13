# ADR-0001: PostgreSQL and pgvector as the system of record

- Status: Accepted
- Date: 2026-08-10

## Context

EarthLens persists source metadata, document embeddings, full-text search
fields, conversations, responses, retrieval traces, and feedback. Operational
tool outcomes are emitted as structured logs in the lean MVP. The local stack
should remain understandable and reproducible.

## Decision

Use PostgreSQL 16 with pgvector. Use PostgreSQL full-text search for the initial
lexical path and pgvector for dense candidates. Manage schema changes only with
Alembic migrations.

## Consequences

- One transactional system can support retrieval and observability during the
  course-scale MVP.
- Retrieval implementations remain behind interfaces so a dedicated engine can
  replace either path if evaluation justifies it.
- Vector indexes and query plans must be measured as the corpus grows.
