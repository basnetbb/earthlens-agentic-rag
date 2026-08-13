# syntax=docker/dockerfile:1.7
FROM ghcr.io/astral-sh/uv:0.12.3 AS uv

FROM python:3.11.15-slim-bookworm AS runtime

COPY --from=uv /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

RUN addgroup --system earthlens && adduser --system --ingroup earthlens earthlens

COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --extra models --extra orchestration --no-install-project

COPY alembic.ini ./
COPY migrations ./migrations
COPY data ./data
COPY src ./src
RUN uv sync --frozen --no-dev --extra models --extra orchestration \
    && mkdir -p /app/artifacts /app/data/cache/documents \
    && chown -R earthlens:earthlens /app/artifacts /app/data/cache

RUN apt-get update \
    && apt-get install --yes --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*

ENV MPLCONFIGDIR=/tmp/matplotlib

USER earthlens
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)" || exit 1

CMD ["uvicorn", "earthlens.main:app", "--host", "0.0.0.0", "--port", "8000"]
