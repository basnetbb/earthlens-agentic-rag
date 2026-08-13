"""Metric correctness tests for document-level retrieval judgments."""

from earthlens.evaluation.retrieval import EvaluationQuestion, evaluate
from earthlens.retrieval.baselines import RetrievalResult
from earthlens.schemas.documents import DocumentChunk


def _chunk(identifier: str, source_id: str) -> DocumentChunk:
    return DocumentChunk(
        id=identifier,
        document_id="00000000-0000-0000-0000-000000000010",
        source_id=source_id,
        source_title=source_id,
        source_url="https://example.com",
        source_version=None,
        content_sha256="a" * 64,
        section_heading="Section",
        page_number=None,
        chunk_index=0,
        text="text",
        token_count=1,
    )


class DuplicateSourceRetriever:
    def search(self, query: str, *, top_k: int) -> list[RetrievalResult]:
        del query, top_k
        return [
            RetrievalResult(
                chunk=_chunk("00000000-0000-0000-0000-000000000001", "relevant"),
                score=2.0,
                rank=1,
                method="lexical",
            ),
            RetrievalResult(
                chunk=_chunk("00000000-0000-0000-0000-000000000002", "relevant"),
                score=1.0,
                rank=2,
                method="lexical",
            ),
        ]


def test_document_level_ndcg_does_not_credit_duplicate_chunks() -> None:
    question = EvaluationQuestion(
        id="q1",
        question="question",
        relevant_source_ids=("relevant",),
        relevant_section_headings=(),
        split="test",
        category="factual",
        answerable=True,
        expected_terms=(),
        review_status="reviewed",
    )

    result = evaluate([question], DuplicateSourceRetriever(), top_k=5)

    assert result["ndcg_at_5"] == 1.0
