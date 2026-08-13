"""Section-aware, tokenizer-bounded chunk generation."""

import hashlib
from uuid import NAMESPACE_URL, UUID, uuid5

import tiktoken

from earthlens.schemas.documents import DocumentChunk, DownloadedDocument, ParsedSection


def stable_document_id(source_id: str, content_sha256: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"earthlens:document:{source_id}:{content_sha256}"))


class SectionChunker:
    """Split within semantic sections and retain a bounded token overlap."""

    def __init__(self, *, target_tokens: int, overlap_tokens: int) -> None:
        if target_tokens <= 0 or overlap_tokens < 0 or overlap_tokens >= target_tokens:
            raise ValueError("chunk sizes require target > overlap >= 0")
        self.target_tokens = target_tokens
        self.overlap_tokens = overlap_tokens
        self.encoding = tiktoken.get_encoding("cl100k_base")

    def chunk(
        self, downloaded: DownloadedDocument, sections: list[ParsedSection]
    ) -> list[DocumentChunk]:
        document_id = stable_document_id(downloaded.source.id, downloaded.sha256)
        chunks: list[DocumentChunk] = []
        chunk_index = 0
        step = self.target_tokens - self.overlap_tokens

        for section in sections:
            token_ids = self.encoding.encode(section.text)
            for start in range(0, len(token_ids), step):
                window = token_ids[start : start + self.target_tokens]
                if not window:
                    continue
                text = self.encoding.decode(window).strip()
                if not text:
                    continue
                text_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
                chunk_id = uuid5(
                    UUID(document_id),
                    f"{section.heading}:{section.page_number}:{chunk_index}:{text_sha}",
                )
                chunks.append(
                    DocumentChunk(
                        id=str(chunk_id),
                        document_id=document_id,
                        source_id=downloaded.source.id,
                        source_title=downloaded.source.title,
                        source_url=str(downloaded.source.url),
                        source_version=downloaded.source.version,
                        content_sha256=downloaded.sha256,
                        section_heading=section.heading,
                        page_number=section.page_number,
                        chunk_index=chunk_index,
                        text=text,
                        token_count=len(window),
                        metadata={"attribution": downloaded.source.attribution},
                    )
                )
                chunk_index += 1
                if start + self.target_tokens >= len(token_ids):
                    break
        return chunks
