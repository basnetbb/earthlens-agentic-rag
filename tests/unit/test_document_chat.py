"""Citation construction and abstention tests."""

import json
from datetime import UTC, datetime
from uuid import UUID

from earthlens.agents.document_chat import DocumentChatService
from earthlens.db.document_store import MemoryDocumentStore, RetrievalLog
from earthlens.llm.provider import LLMResult, LLMUsage
from earthlens.schemas.documents import DocumentChunk, IngestedDocument, SourceSpec


def _populated_store() -> MemoryDocumentStore:
    source = SourceSpec(
        id="usgs_scale",
        title="USGS Scaling Guide",
        owner="USGS",
        url="https://example.com/scale",
        kind="html",
        enabled=True,
        license_status="verified_public_domain",
        license_name="Public Domain",
        license_url="https://example.com/license",
        attribution="USGS",
        intended_use="authoritative_document_rag",
    )
    chunk = DocumentChunk(
        id="00000000-0000-0000-0000-000000000001",
        document_id="00000000-0000-0000-0000-000000000010",
        source_id=source.id,
        source_title=source.title,
        source_url=str(source.url),
        source_version=None,
        content_sha256="a" * 64,
        section_heading="Surface Reflectance",
        page_number=None,
        chunk_index=0,
        text="Surface reflectance uses a scale factor of 0.0000275 and an offset of -0.2.",
        token_count=20,
    )
    document = IngestedDocument(
        id=chunk.document_id,
        source=source,
        content_sha256=chunk.content_sha256,
        retrieved_at=datetime.now(UTC),
        chunks=(chunk,),
    )
    store = MemoryDocumentStore()
    assert store.replace_document(document, embedding_model=None, embedding_revision=None)
    assert not store.replace_document(document, embedding_model=None, embedding_revision=None)
    return store


def test_chat_answer_is_cited_and_logged() -> None:
    store = _populated_store()
    service = DocumentChatService(store=store, retrieval_mode="lexical", top_k=5)

    result = service.answer("What is the surface reflectance scale factor?", conversation_id=None)

    assert result.abstained is False
    assert "[1]" in result.answer
    assert result.citations[0].source_id == "usgs_scale"
    UUID(result.log.conversation_id)
    assert len(store.chat_logs) == 1
    retrieval = store.chat_logs[0]["retrieval"]
    assert isinstance(retrieval, RetrievalLog)
    assert retrieval.configuration == {"method": "lexical", "top_k": 5}
    assert retrieval.component_scores[0]["lexical_score"] > 0


def test_chat_abstains_without_matching_evidence() -> None:
    store = _populated_store()
    service = DocumentChatService(store=store, retrieval_mode="lexical", top_k=5)

    result = service.answer("How do I repair a satellite receiver?", conversation_id=None)

    assert result.abstained is True
    assert result.citations == []
    assert "don't have enough" in result.answer


class GroundedProvider:
    model_id = "grounded-test-model"

    def generate(
        self,
        *,
        instructions: str,
        user_prompt: str,
        temperature: float | None,
        max_output_tokens: int,
    ) -> LLMResult:
        del instructions, user_prompt, temperature, max_output_tokens
        return LLMResult(
            text=json.dumps(
                {
                    "answer": "Use 0.0000275 and an offset of -0.2. [1]",
                    "cited_numbers": [1],
                    "limitations": [],
                    "abstained": False,
                }
            ),
            model=self.model_id,
            usage=LLMUsage(input_tokens=80, output_tokens=20),
        )


def test_grounded_chat_persists_actual_model_and_token_usage() -> None:
    store = _populated_store()
    service = DocumentChatService(
        store=store,
        retrieval_mode="lexical",
        top_k=5,
        answer_configuration="grounded_llm_v3",
        llm_provider=GroundedProvider(),
    )

    result = service.answer("What is the surface reflectance scale factor?", conversation_id=None)

    assert result.llm_invoked is True
    assert result.generation_status == "succeeded"
    assert result.usage == LLMUsage(input_tokens=80, output_tokens=20)
    assert store.chat_logs[0]["model"] == "grounded-test-model"
    assert store.chat_logs[0]["prompt_tokens"] == 80
    assert store.chat_logs[0]["completion_tokens"] == 20
