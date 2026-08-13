"""Monitoring dashboard API contract tests."""

from datetime import UTC, date, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from earthlens.api.dependencies import get_monitoring_store
from earthlens.db.monitoring_store import MemoryMonitoringStore
from earthlens.schemas.monitoring import CategoryMetric, DailyMetric, MonitoringSummary


def _summary() -> MonitoringSummary:
    return MonitoringSummary(
        generated_at=datetime.now(UTC),
        window_days=14,
        total_responses=3,
        average_latency_ms=1250,
        total_tokens=2400,
        feedback_count=2,
        positive_feedback_rate=0.5,
        daily=[
            DailyMetric(
                day=date(2026, 8, 13),
                responses=3,
                average_latency_ms=1250,
                tokens=2400,
            )
        ],
        outcomes=[CategoryMetric(label="LLM answer", value=3)],
        models=[CategoryMetric(label="claude-sonnet-4-6", value=3)],
        retrieval_methods=[CategoryMetric(label="hybrid_reranked", value=3)],
        feedback=[
            CategoryMetric(label="positive", value=1),
            CategoryMetric(label="negative", value=1),
        ],
    )


def test_monitoring_summary_returns_aggregates(client: TestClient) -> None:
    application = client.app
    assert isinstance(application, FastAPI)
    application.dependency_overrides[get_monitoring_store] = lambda: MemoryMonitoringStore(
        _summary()
    )

    response = client.get("/api/v1/monitoring/summary?days=30")

    assert response.status_code == 200
    payload = response.json()
    assert payload["window_days"] == 30
    assert payload["total_responses"] == 3
    assert payload["retrieval_methods"] == [{"label": "hybrid_reranked", "value": 3}]
    assert {"question", "answer", "prompt", "credentials"}.isdisjoint(payload)


def test_monitoring_window_is_bounded(client: TestClient) -> None:
    assert client.get("/api/v1/monitoring/summary?days=0").status_code == 422
    assert client.get("/api/v1/monitoring/summary?days=91").status_code == 422
