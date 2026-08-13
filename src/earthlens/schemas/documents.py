"""Document-ingestion and retrieval data contracts."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class SourceSpec(BaseModel):
    """One explicitly registered external document source."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    title: str
    owner: str
    url: HttpUrl
    kind: Literal["html", "pdf"]
    enabled: bool
    license_status: str
    license_name: str | None = None
    license_url: HttpUrl | None = None
    attribution: str | None = None
    intended_use: str
    version: str | None = None


class SourceRegistryData(BaseModel):
    """Versioned source-registry file."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    sources: list[SourceSpec]


@dataclass(frozen=True)
class DownloadedDocument:
    """Downloaded bytes plus cache and provenance metadata."""

    source: SourceSpec
    content: bytes
    sha256: str
    retrieved_at: datetime
    etag: str | None = None
    last_modified: str | None = None
    from_cache: bool = False


@dataclass(frozen=True)
class ParsedSection:
    """A semantic source section, preserving a page when one exists."""

    heading: str
    text: str
    page_number: int | None = None


@dataclass(frozen=True)
class DocumentChunk:
    """Stable chunk prepared for storage and retrieval."""

    id: str
    document_id: str
    source_id: str
    source_title: str
    source_url: str
    source_version: str | None
    content_sha256: str
    section_heading: str
    page_number: int | None
    chunk_index: int
    text: str
    token_count: int
    embedding: tuple[float, ...] | None = None
    metadata: dict[str, str | int | float | bool | None] = field(default_factory=dict)


@dataclass(frozen=True)
class IngestedDocument:
    """A parsed document and its complete replacement chunk set."""

    id: str
    source: SourceSpec
    content_sha256: str
    retrieved_at: datetime
    chunks: tuple[DocumentChunk, ...]
