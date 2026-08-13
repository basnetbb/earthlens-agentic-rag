"""Versioned documentation chat API tests."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from earthlens.agents.document_chat import DocumentChatService
from earthlens.api.dependencies import get_document_chat_service
from earthlens.db.document_store import MemoryDocumentStore


def test_chat_endpoint_validates_and_returns_abstention(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    service = DocumentChatService(store=MemoryDocumentStore(), retrieval_mode="lexical", top_k=5)
    app.dependency_overrides[get_document_chat_service] = lambda: service

    response = client.post("/api/v1/chat", json={"question": "Unknown Landsat question"})

    assert response.status_code == 200
    body = response.json()
    assert body["route"] == "documentation_question"
    assert body["abstained"] is True
    assert body["citations"] == []
    assert body["tool_runs"] == []
    assert body["llm_invoked"] is False
    assert body["generation_status"] == "not_invoked"
    assert body["prompt_tokens"] == 0


def test_chat_endpoint_rejects_blank_question(client: TestClient) -> None:
    response = client.post("/api/v1/chat", json={"question": "   "})

    assert response.status_code == 422
