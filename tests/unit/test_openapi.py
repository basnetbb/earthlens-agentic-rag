"""Documented API surface and request examples."""

from fastapi.testclient import TestClient


def test_openapi_exposes_the_supported_operations(client: TestClient) -> None:
    document = client.get("/openapi.json").json()
    operations = {
        (method.upper(), path) for path, methods in document["paths"].items() for method in methods
    }
    assert operations == {
        ("GET", "/api/v1/health"),
        ("GET", "/api/v1/monitoring/summary"),
        ("POST", "/api/v1/chat"),
        ("POST", "/api/v1/scenes/search"),
        ("POST", "/api/v1/analysis/ndvi"),
        ("POST", "/api/v1/feedback"),
    }
    schemas = document["components"]["schemas"]
    assert "example" in schemas["ChatRequest"]
    assert "example" in schemas["SceneSearchRequest"]
    assert "example" in schemas["NdviRequest"]
    assert "examples" in schemas["FeedbackRequest"]
