"""Prefect orchestration metadata tests."""

from earthlens.ingestion.prefect_flow import document_ingestion_flow, ingest_registered_documents


def test_ingestion_is_a_named_prefect_flow_with_retries() -> None:
    assert document_ingestion_flow.name == "earthlens-document-ingestion"
    assert ingest_registered_documents.name == "download-parse-embed-and-persist"
    assert ingest_registered_documents.retries == 2
