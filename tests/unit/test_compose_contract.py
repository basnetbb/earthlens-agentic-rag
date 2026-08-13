"""Offline checks for the Compose service contract."""

from pathlib import Path

import yaml


def test_required_compose_services() -> None:
    document = yaml.safe_load(Path("docker-compose.yml").read_text())
    services = document["services"]
    assert {"postgres", "prefect", "migrate", "ingest-docs", "api", "ui"} <= services.keys()
    assert services["migrate"]["command"] == ["alembic", "upgrade", "head"]
    assert services["ingest-docs"]["command"] == ["earthlens-prefect-ingest"]
    assert services["ingest-docs"]["environment"]["PREFECT_API_URL"] == ("http://prefect:4200/api")
    assert services["ingest-docs"]["depends_on"]["prefect"]["condition"] == "service_healthy"
    assert services["api"]["depends_on"]["migrate"]["condition"] == (
        "service_completed_successfully"
    )
    assert services["ingest-docs"]["depends_on"]["migrate"]["condition"] == (
        "service_completed_successfully"
    )
    assert services["ui"]["depends_on"]["api"]["condition"] == "service_healthy"
    for service_name in ("api", "ingest-docs"):
        service = services[service_name]
        assert service["environment"]["HF_HOME"] == "/app/data/cache/models/huggingface"
        assert "cache_data:/app/data/cache" in service["volumes"]
