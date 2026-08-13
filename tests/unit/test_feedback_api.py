"""Feedback endpoint validation and repository contract tests."""

from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from earthlens.api.dependencies import get_feedback_store
from earthlens.db.feedback_store import MemoryFeedbackStore


def test_feedback_can_be_submitted_and_read_back(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    store = MemoryFeedbackStore()
    app.dependency_overrides[get_feedback_store] = lambda: store
    response_id = uuid4()

    response = client.post(
        "/api/v1/feedback",
        json={
            "response_id": str(response_id),
            "rating": 1,
            "comment": "  Useful   answer. ",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["response_id"] == str(response_id)
    assert body["rating"] == 1
    assert body["comment"] == "Useful answer."
    assert store.get_feedback(UUID(body["feedback_id"])) is not None


def test_feedback_rejects_invalid_rating_and_missing_reference(client: TestClient) -> None:
    invalid_rating = client.post(
        "/api/v1/feedback",
        json={"response_id": str(uuid4()), "rating": 0},
    )
    missing_reference = client.post("/api/v1/feedback", json={"rating": -1})

    assert invalid_rating.status_code == 422
    assert missing_reference.status_code == 422
