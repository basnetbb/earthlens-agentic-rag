"""Prefect-orchestrated authoritative-document ingestion flow."""

import argparse
from dataclasses import asdict
from typing import cast

from prefect import flow, get_run_logger, task

from earthlens.config.settings import get_settings
from earthlens.ingestion.document_ingest import IngestionSummary, _build_pipeline


@task(  # type: ignore[untyped-decorator]
    name="download-parse-embed-and-persist", retries=2, retry_delay_seconds=[5, 20]
)
def ingest_registered_documents(*, dry_run: bool, no_embeddings: bool) -> dict[str, object]:
    """Run the idempotent ingestion unit with task-level retry and state tracking."""
    pipeline = _build_pipeline(get_settings(), dry_run=dry_run, no_embeddings=no_embeddings)
    try:
        summary: IngestionSummary = pipeline.run(dry_run=dry_run)
    finally:
        pipeline.downloader.close()
    return asdict(summary)


@flow(name="earthlens-document-ingestion", log_prints=True)  # type: ignore[untyped-decorator]
def document_ingestion_flow(
    *, dry_run: bool = False, no_embeddings: bool = False
) -> dict[str, object]:
    """Track and execute one repeatable ingestion run through Prefect."""
    summary = cast(
        dict[str, object],
        ingest_registered_documents(dry_run=dry_run, no_embeddings=no_embeddings),
    )
    get_run_logger().info("Ingestion completed", extra={"summary": summary})
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-embeddings", action="store_true")
    args = parser.parse_args()
    summary = document_ingestion_flow(
        dry_run=bool(args.dry_run), no_embeddings=bool(args.no_embeddings)
    )
    print(
        "prefect document ingestion: "
        f"sources={summary['sources']} chunks={summary['chunks']} "
        f"inserted={summary['inserted_documents']} "
        f"unchanged={summary['unchanged_documents']} dry_run={summary['dry_run']}"
    )


if __name__ == "__main__":
    main()
