"""Document and chat persistence interfaces and PostgreSQL implementation."""

from dataclasses import dataclass
from typing import Protocol
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.orm import Session, sessionmaker

from earthlens.db.tables import (
    chunks,
    conversations,
    documents,
    responses,
    retrieval_events,
    sources,
)
from earthlens.schemas.documents import DocumentChunk, IngestedDocument


@dataclass(frozen=True)
class RetrievalLog:
    method: str
    candidate_ids: list[str]
    ranks: list[int]
    scores: list[float]
    configuration: dict[str, str | int | float | bool | None]
    component_scores: list[dict[str, float | int]]


@dataclass(frozen=True)
class ChatLog:
    conversation_id: str
    response_id: str
    retrieval_trace_id: str


class DocumentStore(Protocol):
    """Persistence required by ingestion and documentation chat."""

    def replace_document(
        self,
        document: IngestedDocument,
        *,
        embedding_model: str | None,
        embedding_revision: str | None,
    ) -> bool: ...

    def load_active_chunks(self) -> list[DocumentChunk]: ...

    def save_chat(
        self,
        *,
        conversation_id: str | None,
        question: str,
        answer: str,
        route: str,
        model: str | None,
        prompt_version: str,
        latency_ms: float,
        abstained: bool,
        prompt_tokens: int,
        completion_tokens: int,
        retrieval: RetrievalLog,
    ) -> ChatLog: ...


class PostgresDocumentStore:
    """Transactional PostgreSQL store; schema changes remain Alembic-owned."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def replace_document(
        self,
        document: IngestedDocument,
        *,
        embedding_model: str | None,
        embedding_revision: str | None,
    ) -> bool:
        source_uuid = uuid5(NAMESPACE_URL, str(document.source.url))
        document_uuid = UUID(document.id)
        with self.session_factory.begin() as session:
            existing = session.scalar(select(documents.c.id).where(documents.c.id == document_uuid))
            if existing is not None:
                return False

            source_values = {
                "id": source_uuid,
                "source_key": document.source.id,
                "title": document.source.title,
                "url": str(document.source.url),
                "owner": document.source.owner,
                "license_name": document.source.license_name,
                "license_url": str(document.source.license_url),
                "attribution": document.source.attribution,
                "version": document.source.version,
                "content_sha256": document.content_sha256,
                "retrieved_at": document.retrieved_at,
            }
            upsert = postgres_insert(sources).values(**source_values)
            session.execute(
                upsert.on_conflict_do_update(
                    index_elements=[sources.c.source_key],
                    set_={key: value for key, value in source_values.items() if key != "id"},
                )
            )
            session.execute(
                update(documents)
                .where(documents.c.source_id == source_uuid)
                .values(is_active=False)
            )
            session.execute(
                insert(documents).values(
                    id=document_uuid,
                    source_id=source_uuid,
                    content_sha256=document.content_sha256,
                    is_active=True,
                )
            )
            if document.chunks:
                session.execute(
                    insert(chunks),
                    [
                        {
                            "id": UUID(chunk.id),
                            "document_id": document_uuid,
                            "chunk_index": chunk.chunk_index,
                            "section_heading": chunk.section_heading,
                            "page_number": chunk.page_number,
                            "text": chunk.text,
                            "token_count": chunk.token_count,
                            "embedding": list(chunk.embedding) if chunk.embedding else None,
                            "embedding_model": embedding_model if chunk.embedding else None,
                            "embedding_revision": embedding_revision if chunk.embedding else None,
                            "metadata_json": chunk.metadata,
                        }
                        for chunk in document.chunks
                    ],
                )
        return True

    def load_active_chunks(self) -> list[DocumentChunk]:
        statement = (
            select(
                chunks,
                documents.c.content_sha256,
                sources.c.source_key,
                sources.c.title,
                sources.c.url,
                sources.c.version,
            )
            .select_from(
                chunks.join(documents, chunks.c.document_id == documents.c.id).join(
                    sources, documents.c.source_id == sources.c.id
                )
            )
            .where(documents.c.is_active.is_(True))
            .order_by(sources.c.source_key, chunks.c.chunk_index)
        )
        with self.session_factory() as session:
            rows = session.execute(statement).mappings().all()
        return [
            DocumentChunk(
                id=str(row["id"]),
                document_id=str(row["document_id"]),
                source_id=str(row["source_key"]),
                source_title=str(row["title"]),
                source_url=str(row["url"]),
                source_version=str(row["version"]) if row["version"] else None,
                content_sha256=str(row["content_sha256"]),
                section_heading=str(row["section_heading"]),
                page_number=int(row["page_number"]) if row["page_number"] else None,
                chunk_index=int(row["chunk_index"]),
                text=str(row["text"]),
                token_count=int(row["token_count"]),
                embedding=tuple(float(value) for value in row["embedding"])
                if row["embedding"]
                else None,
                metadata=dict(row["metadata_json"]),
            )
            for row in rows
        ]

    def save_chat(
        self,
        *,
        conversation_id: str | None,
        question: str,
        answer: str,
        route: str,
        model: str | None,
        prompt_version: str,
        latency_ms: float,
        abstained: bool,
        prompt_tokens: int,
        completion_tokens: int,
        retrieval: RetrievalLog,
    ) -> ChatLog:
        conversation_uuid = UUID(conversation_id) if conversation_id else uuid4()
        response_uuid = uuid4()
        trace_uuid = uuid4()
        with self.session_factory.begin() as session:
            conversation_insert = postgres_insert(conversations).values(id=conversation_uuid)
            session.execute(
                conversation_insert.on_conflict_do_nothing(index_elements=[conversations.c.id])
            )
            session.execute(
                insert(responses).values(
                    id=response_uuid,
                    conversation_id=conversation_uuid,
                    question=question,
                    answer=answer,
                    route=route,
                    model=model,
                    prompt_version=prompt_version,
                    latency_ms=latency_ms,
                    abstained=abstained,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                )
            )
            session.execute(
                insert(retrieval_events).values(
                    id=trace_uuid,
                    response_id=response_uuid,
                    query=question,
                    method=retrieval.method,
                    candidate_ids=retrieval.candidate_ids,
                    ranks=retrieval.ranks,
                    scores=retrieval.scores,
                    configuration_json=retrieval.configuration,
                    component_scores_json=retrieval.component_scores,
                )
            )
        return ChatLog(
            conversation_id=str(conversation_uuid),
            response_id=str(response_uuid),
            retrieval_trace_id=str(trace_uuid),
        )


class MemoryDocumentStore:
    """Deterministic store for evaluation and credential-free tests."""

    def __init__(self) -> None:
        self._documents: dict[str, IngestedDocument] = {}
        self._active_by_source: dict[str, str] = {}
        self.chat_logs: list[dict[str, object]] = []

    def replace_document(
        self,
        document: IngestedDocument,
        *,
        embedding_model: str | None,
        embedding_revision: str | None,
    ) -> bool:
        del embedding_model, embedding_revision
        if document.id in self._documents:
            return False
        self._documents[document.id] = document
        self._active_by_source[document.source.id] = document.id
        return True

    def load_active_chunks(self) -> list[DocumentChunk]:
        active_documents = [
            self._documents[document_id]
            for _, document_id in sorted(self._active_by_source.items())
        ]
        return [chunk for document in active_documents for chunk in document.chunks]

    def save_chat(
        self,
        *,
        conversation_id: str | None,
        question: str,
        answer: str,
        route: str,
        model: str | None,
        prompt_version: str,
        latency_ms: float,
        abstained: bool,
        prompt_tokens: int,
        completion_tokens: int,
        retrieval: RetrievalLog,
    ) -> ChatLog:
        conversation_uuid = UUID(conversation_id) if conversation_id else uuid4()
        response_uuid = uuid4()
        trace_uuid = uuid4()
        self.chat_logs.append(
            {
                "conversation_id": str(conversation_uuid),
                "response_id": str(response_uuid),
                "question": question,
                "answer": answer,
                "route": route,
                "model": model,
                "prompt_version": prompt_version,
                "latency_ms": latency_ms,
                "abstained": abstained,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "retrieval": retrieval,
            }
        )
        return ChatLog(
            conversation_id=str(conversation_uuid),
            response_id=str(response_uuid),
            retrieval_trace_id=str(trace_uuid),
        )
