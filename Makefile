.DEFAULT_GOAL := help

.PHONY: help setup setup-models format lint typecheck test check run migrate compose-config up down ingest-docs ingest-docs-dry-run evaluate-lexical evaluate-dense evaluate-hybrid evaluate-reranked evaluate evaluate-answers evaluate-llm

help: ## Show available commands
	@awk 'BEGIN {FS = ":.*## "; printf "EarthLens commands:\n"} /^[a-zA-Z_-]+:.*## / {printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install locked application and development dependencies
	uv sync --frozen --extra models --extra orchestration
	uv run pre-commit install

setup-models: ## Install the pinned CPU embedding and reranking stack
	uv sync --frozen --extra models

format: ## Format Python sources
	uv run ruff format .
	uv run ruff check --fix .

lint: ## Check formatting and lint rules
	uv run ruff format --check .
	uv run ruff check .

typecheck: ## Run strict static typing checks
	uv run mypy

test: ## Run tests that require no live network or paid credentials
	uv run pytest -m "not live_network and not paid_model"

check: lint typecheck test ## Run the local quality gate

run: ## Start the API on the host
	uv run uvicorn earthlens.main:app --reload --host 0.0.0.0 --port 8000

migrate: ## Apply all database migrations
	uv run alembic upgrade head

ingest-docs: ## Ingest enabled documents with dense embeddings into PostgreSQL
	PREFECT_API_URL=http://localhost:4200/api uv run earthlens-prefect-ingest

ingest-docs-dry-run: ## Download, parse, and chunk without models or database writes
	PREFECT_API_URL=http://localhost:4200/api uv run earthlens-prefect-ingest --dry-run --no-embeddings

evaluate-lexical: ## Publish held-out BM25 retrieval results
	uv run earthlens-evaluate-retrieval --mode lexical --split test --output evaluation/reports/retrieval/lexical-test.json

evaluate-dense: ## Publish held-out dense retrieval results
	uv run earthlens-evaluate-retrieval --mode dense --split test --output evaluation/reports/retrieval/dense-test.json

evaluate-hybrid: ## Publish held-out RRF retrieval results
	uv run earthlens-evaluate-retrieval --mode hybrid --split test --output evaluation/reports/retrieval/hybrid-test.json

evaluate-reranked: ## Publish held-out RRF plus cross-encoder results
	uv run earthlens-evaluate-retrieval --mode hybrid_reranked --split test --output evaluation/reports/retrieval/hybrid-reranked-test.json

evaluate: evaluate-lexical evaluate-dense evaluate-hybrid evaluate-reranked ## Run all retrieval configurations

evaluate-answers: ## Compare both held-out answer configurations
	uv run earthlens-evaluate-answers --configuration all --retrieval-mode hybrid_reranked --split test --output evaluation/reports/answers/deterministic-configurations-test.json

evaluate-llm: ## Compare both grounded LLM prompts (uses the configured paid provider)
	uv run earthlens-evaluate-llm --split test --output evaluation/reports/generated/llm-prompt-comparison.json

compose-config: ## Validate the Docker Compose model
	docker compose config --quiet

up: ## Start PostgreSQL, Prefect, migrations, API, and web interface
	docker compose up --build -d postgres prefect migrate api ui

down: ## Stop the local stack without deleting persistent data
	docker compose down
