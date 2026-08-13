# Database migrations

Alembic owns every persistent schema change. Run migrations with:

```bash
uv run alembic upgrade head
```

The initial revision enables the PostgreSQL extensions used by the application.
Later revisions add the document RAG, retrieval trace, and feedback tables.

The current single head is `20260811_0004`. It includes document RAG tables,
retrieval configuration traces, and constrained response/conversation feedback.

The monitoring endpoint aggregates the existing response, retrieval-event, and
feedback tables, so the dashboard does not require an additional schema
revision. Prefect execution metadata is isolated in the Prefect service volume
and is not managed by application Alembic migrations.
