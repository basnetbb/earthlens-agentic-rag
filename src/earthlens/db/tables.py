"""SQLAlchemy table metadata matching the Alembic-managed schema."""

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

metadata = MetaData()

sources = Table(
    "sources",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_key", String(160), nullable=False, unique=True),
    Column("title", Text, nullable=False),
    Column("url", Text, nullable=False, unique=True),
    Column("owner", Text, nullable=False),
    Column("license_name", Text, nullable=False),
    Column("license_url", Text, nullable=False),
    Column("attribution", Text, nullable=False),
    Column("version", Text),
    Column("content_sha256", String(64), nullable=False),
    Column("retrieved_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

documents = Table(
    "documents",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("source_id", UUID(as_uuid=True), ForeignKey("sources.id"), nullable=False),
    Column("content_sha256", String(64), nullable=False),
    Column("is_active", Boolean, nullable=False, server_default="true"),
    Column("ingested_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("source_id", "content_sha256", name="uq_documents_source_checksum"),
)

chunks = Table(
    "chunks",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column(
        "document_id",
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("chunk_index", Integer, nullable=False),
    Column("section_heading", Text, nullable=False),
    Column("page_number", Integer),
    Column("text", Text, nullable=False),
    Column("token_count", Integer, nullable=False),
    Column("embedding", Vector(384)),
    Column("embedding_model", Text),
    Column("embedding_revision", Text),
    Column("metadata_json", JSON, nullable=False, server_default="{}"),
    UniqueConstraint("document_id", "chunk_index", name="uq_chunks_document_index"),
)

conversations = Table(
    "conversations",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

responses = Table(
    "responses",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("conversation_id", UUID(as_uuid=True), ForeignKey("conversations.id"), nullable=False),
    Column("question", Text, nullable=False),
    Column("answer", Text, nullable=False),
    Column("route", String(64), nullable=False),
    Column("model", Text),
    Column("prompt_version", String(64), nullable=False),
    Column("latency_ms", Float, nullable=False),
    Column("prompt_tokens", Integer, nullable=False, server_default="0"),
    Column("completion_tokens", Integer, nullable=False, server_default="0"),
    Column("abstained", Boolean, nullable=False, server_default="false"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

retrieval_events = Table(
    "retrieval_events",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("response_id", UUID(as_uuid=True), ForeignKey("responses.id"), nullable=False),
    Column("query", Text, nullable=False),
    Column("method", String(32), nullable=False),
    Column("candidate_ids", JSON, nullable=False),
    Column("ranks", JSON, nullable=False),
    Column("scores", JSON, nullable=False),
    Column("configuration_json", JSON, nullable=False, server_default="{}"),
    Column("component_scores_json", JSON, nullable=False, server_default="[]"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

feedback = Table(
    "feedback",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("response_id", UUID(as_uuid=True), ForeignKey("responses.id", ondelete="CASCADE")),
    Column(
        "conversation_id",
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
    ),
    Column("rating", Integer, nullable=False),
    Column("comment", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("rating IN (-1, 1)", name="ck_feedback_rating"),
    CheckConstraint(
        "response_id IS NOT NULL OR conversation_id IS NOT NULL",
        name="ck_feedback_reference",
    ),
)
