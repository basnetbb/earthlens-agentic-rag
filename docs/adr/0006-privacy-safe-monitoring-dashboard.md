# ADR-0006: Privacy-safe application monitoring dashboard

- Status: Accepted
- Date: 2026-08-13

## Context

EarthLens already persisted responses, retrieval traces, token usage, model
identity, and user feedback, but reviewers and operators had no consolidated
view of application behavior. Returning raw prompts or answers to a browser
dashboard would create unnecessary privacy and data-exposure risk.

## Decision

Expose `GET /api/v1/monitoring/summary` as a read-only aggregate endpoint with a
validated 1- to 90-day window. It reports response counts, average latency,
token totals, answer outcomes, model usage, retrieval methods, and feedback
counts. It never returns question text, answer text, prompts, credentials,
database URLs, or signed asset URLs.

Add a React Monitoring view with four headline metrics and six charts:
responses per day, average latency, tokens per day, answer outcomes, retrieval
methods, and feedback ratings. Continue collecting thumbs-up and thumbs-down
feedback through the existing response-linked endpoint.

## Consequences

- Reviewers can verify usage, performance, retrieval, generation, and feedback
  behavior from the same application interface.
- The dashboard queries PostgreSQL aggregates without adding another analytics
  datastore or client-side chart dependency.
- Course-scale access remains unauthenticated; production deployment would need
  authentication and authorization around operational metrics.
