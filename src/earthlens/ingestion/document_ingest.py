"""Repeatable command for registered authoritative-document ingestion."""

import argparse
from dataclasses import dataclass, replace

from earthlens.config.settings import Settings, get_settings
from earthlens.db.document_store import DocumentStore, PostgresDocumentStore
from earthlens.db.session import create_session_factory
from earthlens.ingestion.chunking import SectionChunker, stable_document_id
from earthlens.ingestion.downloader import DocumentDownloader
from earthlens.ingestion.parsers import parser_for
from earthlens.ingestion.source_registry import load_source_registry
from earthlens.retrieval.embedder import DocumentEmbedder, SentenceTransformerEmbedder
from earthlens.schemas.documents import IngestedDocument


@dataclass(frozen=True)
class IngestionSummary:
    sources: int
    chunks: int
    inserted_documents: int
    unchanged_documents: int
    dry_run: bool
    embeddings_created: bool


class DocumentIngestionPipeline:
    """Prepare and transactionally replace changed registered documents."""

    def __init__(
        self,
        *,
        settings: Settings,
        downloader: DocumentDownloader,
        chunker: SectionChunker,
        store: DocumentStore | None,
        embedder: DocumentEmbedder | None,
    ) -> None:
        self.settings = settings
        self.downloader = downloader
        self.chunker = chunker
        self.store = store
        self.embedder = embedder

    def prepare(self) -> list[IngestedDocument]:
        """Download, parse, chunk, and optionally embed every enabled source."""
        prepared: list[IngestedDocument] = []
        for source in load_source_registry(self.settings.source_registry_path):
            downloaded = self.downloader.download(source)
            sections = parser_for(source.kind).parse(downloaded.content, default_title=source.title)
            chunks = self.chunker.chunk(downloaded, sections)
            if self.embedder is not None and chunks:
                vectors = self.embedder.encode([chunk.text for chunk in chunks])
                chunks = [
                    replace(chunk, embedding=tuple(float(value) for value in vector))
                    for chunk, vector in zip(chunks, vectors, strict=True)
                ]
            prepared.append(
                IngestedDocument(
                    id=stable_document_id(source.id, downloaded.sha256),
                    source=source,
                    content_sha256=downloaded.sha256,
                    retrieved_at=downloaded.retrieved_at,
                    chunks=tuple(chunks),
                )
            )
        return prepared

    def run(self, *, dry_run: bool) -> IngestionSummary:
        documents = self.prepare()
        inserted = 0
        unchanged = 0
        if not dry_run:
            if self.store is None:
                raise RuntimeError("a document store is required outside dry-run mode")
            for document in documents:
                changed = self.store.replace_document(
                    document,
                    embedding_model=self.embedder.model_id if self.embedder else None,
                    embedding_revision=self.embedder.revision if self.embedder else None,
                )
                inserted += int(changed)
                unchanged += int(not changed)
        return IngestionSummary(
            sources=len(documents),
            chunks=sum(len(document.chunks) for document in documents),
            inserted_documents=inserted,
            unchanged_documents=unchanged,
            dry_run=dry_run,
            embeddings_created=self.embedder is not None,
        )


def _build_pipeline(
    settings: Settings, *, dry_run: bool, no_embeddings: bool
) -> DocumentIngestionPipeline:
    embedder: DocumentEmbedder | None = None
    if not no_embeddings:
        embedder = SentenceTransformerEmbedder(
            model_id=settings.document_embedding_model,
            revision=settings.document_embedding_revision,
            dimensions=settings.document_embedding_dimensions,
            batch_size=settings.embedding_batch_size,
        )
    store: DocumentStore | None = None
    if not dry_run:
        session_factory = create_session_factory(
            str(settings.database_url), settings.database_connect_timeout_seconds
        )
        store = PostgresDocumentStore(session_factory)
    downloader = DocumentDownloader(
        settings.document_cache_dir,
        timeout_seconds=settings.download_timeout_seconds,
        max_attempts=settings.download_max_attempts,
    )
    chunker = SectionChunker(
        target_tokens=settings.chunk_target_tokens,
        overlap_tokens=settings.chunk_overlap_tokens,
    )
    return DocumentIngestionPipeline(
        settings=settings,
        downloader=downloader,
        chunker=chunker,
        store=store,
        embedder=embedder,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true", help="prepare content without database writes"
    )
    parser.add_argument(
        "--no-embeddings",
        action="store_true",
        help="skip dense embeddings (useful for a lightweight parser smoke test)",
    )
    args = parser.parse_args()
    pipeline = _build_pipeline(
        get_settings(), dry_run=bool(args.dry_run), no_embeddings=bool(args.no_embeddings)
    )
    try:
        summary = pipeline.run(dry_run=bool(args.dry_run))
    finally:
        pipeline.downloader.close()
    print(
        "document ingestion: "
        f"sources={summary.sources} chunks={summary.chunks} "
        f"inserted={summary.inserted_documents} unchanged={summary.unchanged_documents} "
        f"dry_run={summary.dry_run} embeddings={summary.embeddings_created}"
    )


if __name__ == "__main__":
    main()
