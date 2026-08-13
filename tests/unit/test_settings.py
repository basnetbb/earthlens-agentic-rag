"""Configuration safety tests."""

import pytest
from pydantic import ValidationError

from earthlens.config.settings import Settings


def test_defaults_select_the_provider_backed_production_path() -> None:
    settings = Settings(_env_file=None)

    assert settings.environment == "local"
    assert settings.llm_api_key is None
    assert settings.database_connect_timeout_seconds == 2
    assert settings.retrieval_mode == "hybrid_reranked"
    assert settings.answer_configuration == "grounded_llm_v3"
    assert settings.llm_provider == "anthropic"
    assert settings.chat_model == "claude-sonnet-4-6"
    assert settings.llm_prompt_version == "document-answer-grounded-concise-v4"


def test_production_rejects_documented_development_password() -> None:
    with pytest.raises(ValidationError, match="development database password"):
        Settings(
            _env_file=None,
            environment="production",
            database_url=("postgresql+psycopg://earthlens:earthlens_dev_only@database/earthlens"),
        )


def test_production_accepts_non_default_database_credentials() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+psycopg://earthlens:configured@database/earthlens",
        log_json=True,
        llm_api_key="test-secret",
    )

    assert settings.environment == "production"
    assert settings.log_json is True
    assert "test-secret" not in repr(settings)


def test_production_grounded_llm_requires_api_key() -> None:
    with pytest.raises(ValidationError, match="grounded LLM configuration requires"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://earthlens:configured@database/earthlens",
        )


def test_production_grounded_llm_requires_provider() -> None:
    with pytest.raises(ValidationError, match="requires a provider and API key"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://earthlens:configured@database/earthlens",
            llm_provider=None,
            llm_api_key="test-secret",
        )


def test_chunk_overlap_must_be_smaller_than_target() -> None:
    with pytest.raises(ValidationError, match="chunk overlap"):
        Settings(_env_file=None, chunk_target_tokens=100, chunk_overlap_tokens=100)
