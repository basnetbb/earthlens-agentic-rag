# ADR-0005: Prefect for document-ingestion orchestration

- Status: Accepted
- Date: 2026-08-13

## Context

The original console command made ingestion repeatable but did not provide an
operator view of run state, retries, parameters, duration, or logs. The project
needs observable orchestration without moving document ownership or
idempotency away from the application database.

## Decision

Run the existing document pipeline inside the named
`earthlens-document-ingestion` Prefect flow. Its download, parse, embed, and
persist task retries transient failures twice with increasing delay. Docker
Compose hosts a pinned Prefect server and persistent Prefect state on port
4200. The `ingest-docs` service connects to that server and uses the shared
backend image and model cache.

PostgreSQL content checksums remain authoritative for idempotency. Prefect owns
execution metadata only; it does not own source documents, embeddings, or
application records. The lower-level `earthlens-ingest-docs` command remains
available for focused debugging.

## Consequences

- Operators can inspect flow and task states, duration, parameters, retries,
  and logs through the Prefect UI.
- Repeated runs remain safe and report unchanged documents rather than creating
  duplicates.
- Local Compose requires one additional service and persistent volume.
- The backend image includes the pinned Prefect client dependency.
