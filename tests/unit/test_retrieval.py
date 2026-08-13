"""Lexical and dense baseline behavior."""

import numpy as np

from earthlens.retrieval.baselines import DenseRetriever, LexicalRetriever
from earthlens.retrieval.embedder import FloatMatrix
from earthlens.retrieval.hybrid import CrossEncoderRerankedRetriever, ReciprocalRankFusionRetriever
from earthlens.schemas.documents import DocumentChunk


class FakeEmbedder:
    model_id = "fake"
    revision = "test"
    dimensions = 2

    def encode(self, texts: list[str]) -> FloatMatrix:
        vectors = [[1.0, 0.0] if "cloud" in text.lower() else [0.0, 1.0] for text in texts]
        return np.asarray(vectors, dtype=np.float32)


class FakeReranker:
    model_id = "fake-reranker"
    revision = "test"

    def score(self, query: str, passages: list[str]) -> list[float]:
        return self.score_pairs([(query, passage) for passage in passages])

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        return [2.0 if "temperature" in passage else -1.0 for _, passage in pairs]


def _chunk(identifier: str, text: str, embedding: tuple[float, ...]) -> DocumentChunk:
    return DocumentChunk(
        id=identifier,
        document_id="00000000-0000-0000-0000-000000000010",
        source_id=f"source_{identifier[-1]}",
        source_title="USGS Guide",
        source_url="https://example.com",
        source_version=None,
        content_sha256="a" * 64,
        section_heading="Guidance",
        page_number=None,
        chunk_index=0,
        text=text,
        token_count=5,
        embedding=embedding,
    )


def test_lexical_retrieval_ranks_matching_chunk_first() -> None:
    chunks = [
        _chunk("00000000-0000-0000-0000-000000000001", "QA cloud shadow flags", (1.0, 0.0)),
        _chunk("00000000-0000-0000-0000-000000000002", "temperature scaling", (0.0, 1.0)),
    ]

    results = LexicalRetriever(chunks).search("cloud shadow", top_k=2)

    assert results[0].chunk.id.endswith("1")
    assert results[0].rank == 1
    assert results[0].method == "lexical"


def test_dense_retrieval_uses_normalized_vector_similarity() -> None:
    chunks = [
        _chunk("00000000-0000-0000-0000-000000000001", "quality flags", (1.0, 0.0)),
        _chunk("00000000-0000-0000-0000-000000000002", "scaling", (0.0, 1.0)),
    ]

    results = DenseRetriever(chunks, FakeEmbedder()).search("cloud masking", top_k=2)

    assert results[0].chunk.id.endswith("1")
    assert results[0].score == 1.0
    assert results[0].method == "dense"


def test_rrf_preserves_component_ranks_and_scores() -> None:
    chunks = [
        _chunk("00000000-0000-0000-0000-000000000001", "QA cloud shadow flags", (1.0, 0.0)),
        _chunk("00000000-0000-0000-0000-000000000002", "temperature scaling", (0.0, 1.0)),
    ]
    hybrid = ReciprocalRankFusionRetriever(
        LexicalRetriever(chunks),
        DenseRetriever(chunks, FakeEmbedder()),
        candidate_k=2,
        rrf_k=60,
    )

    results = hybrid.search("cloud shadow", top_k=2)

    assert results[0].method == "hybrid_rrf"
    assert results[0].component_scores["lexical_rank"] == 1
    assert results[0].component_scores["dense_rank"] == 1
    assert results[0].score == 2 / 61


def test_cross_encoder_reranks_and_applies_raw_score_threshold() -> None:
    chunks = [
        _chunk("00000000-0000-0000-0000-000000000001", "QA cloud shadow flags", (1.0, 0.0)),
        _chunk("00000000-0000-0000-0000-000000000002", "temperature scaling", (0.0, 1.0)),
    ]
    hybrid = ReciprocalRankFusionRetriever(
        LexicalRetriever(chunks),
        DenseRetriever(chunks, FakeEmbedder()),
        candidate_k=2,
        rrf_k=60,
    )
    reranked = CrossEncoderRerankedRetriever(
        hybrid,
        FakeReranker(),
        candidate_k=2,
        minimum_score=0.0,
    )

    results = reranked.search("cloud shadow", top_k=2)

    assert [result.chunk.id[-1] for result in results] == ["2"]
    assert results[0].score == 2.0
    assert results[0].component_scores["pre_rerank_rank"] == 2
    assert results[0].component_scores["cross_encoder_score"] == 2.0
