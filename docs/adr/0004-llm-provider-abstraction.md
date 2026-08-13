# ADR-0004: LLM provider abstraction

- Status: Accepted
- Date: 2026-08-10

## Context

The project must compare configurations, run default CI without paid
credentials, and avoid scattering provider-specific model names and response
objects throughout domain logic.

## Decision

Define a narrow provider adapter that accepts versioned instructions and user
evidence, enforces its structured-output schema, then returns normalized text,
token usage, model identity, and provider request metadata. Configure provider,
model, timeouts, retries, and output limits through settings. Tests use a
deterministic fake adapter.

The application implements both OpenAI Responses and Anthropic Messages
adapters. Anthropic Claude Sonnet 4.6 is the evaluated default, with
`document-answer-grounded-concise-v4` selected on the frozen held-out split.
Prompts are code-managed and versioned. Generated JSON is accepted only when
all citation numbers map to retrieved chunks; failed provider or validation
calls use a labeled extractive fallback. Offline tests inject fake adapters and
make no paid calls.

## Consequences

- Routes, evaluation, and response composition remain provider-neutral.
- Provider-specific functionality is isolated and explicitly tested.
- Cost accounting must be versioned because pricing changes independently of
  application code.
