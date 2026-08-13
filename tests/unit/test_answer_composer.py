"""Versioned answer-composer and deterministic rubric behavior."""

from earthlens.agents.answer_composer import FocusedExtractiveComposerV2
from earthlens.evaluation.answers import evaluate_answers
from earthlens.evaluation.retrieval import EvaluationQuestion
from earthlens.retrieval.baselines import RetrievalResult
from earthlens.schemas.documents import DocumentChunk


def _result(score: float = 4.0) -> RetrievalResult:
    chunk = DocumentChunk(
        id="00000000-0000-0000-0000-000000000001",
        document_id="00000000-0000-0000-0000-000000000010",
        source_id="usgs_scale",
        source_title="USGS Scaling Guide",
        source_url="https://example.com/scale",
        source_version=None,
        content_sha256="a" * 64,
        section_heading="Surface Reflectance",
        page_number=None,
        chunk_index=0,
        text=("Background. " * 80) + "Surface reflectance uses scale factor 0.0000275.",
        token_count=200,
    )
    return RetrievalResult(
        chunk=chunk,
        score=score,
        rank=1,
        method="hybrid_reranked",
        component_scores={"cross_encoder_score": score},
    )


class StaticRetriever:
    def __init__(self, results: list[RetrievalResult]) -> None:
        self.results = results

    def search(self, query: str, *, top_k: int) -> list[RetrievalResult]:
        del query
        return self.results[:top_k]


def test_focused_composer_selects_query_aligned_verbatim_window() -> None:
    result = _result()
    answer = FocusedExtractiveComposerV2(excerpt_chars=120).compose(
        "What is the surface reflectance scale factor?", [result]
    )

    assert answer.abstained is False
    assert "0.0000275" in answer.answer
    assert str(answer.citations[0].chunk_id) == result.chunk.id


def test_focused_composer_abstains_below_tuned_threshold() -> None:
    answer = FocusedExtractiveComposerV2(minimum_relevance_score=0.0).compose(
        "Out of scope", [_result(score=-2.0)]
    )

    assert answer.abstained is True
    assert answer.citations == []


def test_answer_evaluation_records_all_four_metrics() -> None:
    result = _result()
    question = EvaluationQuestion(
        id="q1",
        question="What is the surface reflectance scale factor?",
        relevant_source_ids=("usgs_scale",),
        relevant_section_headings=(result.chunk.section_heading,),
        split="test",
        category="factual",
        answerable=True,
        expected_terms=("0.0000275",),
        review_status="reviewed",
    )

    metrics = evaluate_answers(
        [question],
        StaticRetriever([result]),
        FocusedExtractiveComposerV2(excerpt_chars=120),
        top_k=5,
    )

    assert metrics["answer_relevance"] == 1.0
    assert metrics["groundedness"] == 1.0
    assert metrics["citation_correctness"] == 1.0
    assert metrics["appropriate_abstention"] == 1.0
