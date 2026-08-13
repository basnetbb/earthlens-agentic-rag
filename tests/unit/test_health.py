"""Health API contract tests."""

from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from earthlens.api.dependencies import get_database_health, get_llm_health
from earthlens.schemas.health import DependencyHealth


def test_health_reports_healthy_dependencies(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_database_health] = lambda: DependencyHealth(status="healthy")
    app.dependency_overrides[get_llm_health] = lambda: DependencyHealth(status="healthy")

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "EarthLens API"
    assert body["version"] == "0.1.0"
    assert body["environment"] == "test"
    assert body["status"] == "healthy"
    assert body["dependencies"] == {
        "database": {"status": "healthy", "latency_ms": None},
        "llm": {"status": "healthy", "latency_ms": None},
    }
    UUID(response.headers["X-Request-ID"])


def test_health_is_degraded_when_database_is_unavailable(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_database_health] = lambda: DependencyHealth(status="unavailable")
    app.dependency_overrides[get_llm_health] = lambda: DependencyHealth(status="healthy")

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"


def test_invalid_request_id_is_replaced(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_database_health] = lambda: DependencyHealth(status="healthy")
    app.dependency_overrides[get_llm_health] = lambda: DependencyHealth(status="healthy")

    response = client.get("/api/v1/health", headers={"X-Request-ID": "not-a-uuid"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "not-a-uuid"
    UUID(response.headers["X-Request-ID"])


def test_openapi_contains_versioned_health_route(client: TestClient) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


def test_health_is_degraded_when_grounded_llm_is_unconfigured(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_database_health] = lambda: DependencyHealth(status="healthy")
    app.dependency_overrides[get_llm_health] = lambda: DependencyHealth(status="unavailable")

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
