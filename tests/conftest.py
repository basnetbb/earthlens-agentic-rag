"""Shared test fixtures."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from earthlens.config.settings import Settings
from earthlens.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        environment="test",
        log_level="ERROR",
        database_url="postgresql+psycopg://earthlens:test@localhost:55432/earthlens",
        retrieval_mode="lexical",
        answer_configuration="focused_extractive_v2",
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(test_settings)) as test_client:
        yield test_client
