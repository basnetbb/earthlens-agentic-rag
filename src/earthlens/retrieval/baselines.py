"""Evaluable lexical and dense document-retrieval baselines."""

import re
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import numpy as np
from rank_bm25 import BM25Okapi

from earthlens.retrieval.embedder import DocumentEmbedder
from earthlens.schemas.documents import DocumentChunk

TOKEN = re.compile(r"[a-z0-9_]+")
STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "do",
        "does",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "which",
        "with",
    }
)


def tokenize(text: str) -> list[str]:
    return [token for token in TOKEN.findall(text.lower()) if token not in STOP_WORDS]


@dataclass(frozen=True)
class RetrievalResult:
    chunk: DocumentChunk
    score: float
    rank: int
    method: str
    component_scores: dict[str, float | int] = field(default_factory=dict)


class Retriever(Protocol):
    """Common search contract used by APIs and evaluation."""

    def search(self, query: str, *, top_k: int) -> list[RetrievalResult]: ...


@runtime_checkable
class BatchRetriever(Retriever, Protocol):
    """Optional evaluation optimization for equivalent batched inference."""

    def search_many(self, queries: list[str], *, top_k: int) -> list[list[RetrievalResult]]: ...


class LexicalRetriever:
    """In-memory BM25 over the persisted active chunk set."""

    method = "lexical"

    def __init__(self, chunks: list[DocumentChunk]) -> None:
        self.chunks = chunks
        corpus = [tokenize(f"{chunk.section_heading} {chunk.text}") for chunk in chunks]
        self.index = BM25Okapi(corpus) if corpus else None

    def search(self, query: str, *, top_k: int) -> list[RetrievalResult]:
        query_tokens = tokenize(query)
        if self.index is None or not query_tokens:
            return []
        scores = np.asarray(self.index.get_scores(query_tokens), dtype=np.float64)
        candidate_indices = np.argsort(-scores, kind="stable")
        results: list[RetrievalResult] = []
        for index in candidate_indices:
            document_tokens = set(
                tokenize(
                    f"{self.chunks[int(index)].section_heading} {self.chunks[int(index)].text}"
                )
            )
            overlap = set(query_tokens) & document_tokens
            if not overlap:
                continue
            score = max(float(scores[index]), 0.0) + len(overlap) / len(set(query_tokens))
            results.append(
                RetrievalResult(
                    chunk=self.chunks[int(index)],
                    score=score,
                    rank=len(results) + 1,
                    method=self.method,
                    component_scores={"lexical_score": score},
                )
            )
            if len(results) == top_k:
                break
        return results


class DenseRetriever:
    """Cosine retrieval over normalized, persisted sentence embeddings."""

    method = "dense"

    def __init__(self, chunks: list[DocumentChunk], embedder: DocumentEmbedder) -> None:
        pairs = [(chunk, chunk.embedding) for chunk in chunks if chunk.embedding is not None]
        self.chunks = [pair[0] for pair in pairs]
        self.embedder = embedder
        self.matrix = (
            np.asarray([pair[1] for pair in pairs], dtype=np.float32)
            if pairs
            else np.empty((0, embedder.dimensions), dtype=np.float32)
        )

    def search(self, query: str, *, top_k: int) -> list[RetrievalResult]:
        if not query.strip() or not self.chunks:
            return []
        query_vector = self.embedder.encode([query])[0]
        scores = self.matrix @ query_vector
        return self._rank_scores(scores, top_k=top_k)

    def search_many(self, queries: list[str], *, top_k: int) -> list[list[RetrievalResult]]:
        if not queries:
            return []
        if not self.chunks:
            return [[] for _ in queries]
        nonempty_indices = [index for index, query in enumerate(queries) if query.strip()]
        result_sets: list[list[RetrievalResult]] = [[] for _ in queries]
        if not nonempty_indices:
            return result_sets
        query_vectors = self.embedder.encode([queries[index] for index in nonempty_indices])
        score_matrix = query_vectors @ self.matrix.T
        for index, scores in zip(nonempty_indices, score_matrix, strict=True):
            result_sets[index] = self._rank_scores(scores, top_k=top_k)
        return result_sets

    def _rank_scores(self, scores: np.ndarray, *, top_k: int) -> list[RetrievalResult]:
        candidate_indices = np.argsort(-scores, kind="stable")[:top_k]
        return [
            RetrievalResult(
                chunk=self.chunks[int(index)],
                score=float(scores[index]),
                rank=rank,
                method=self.method,
                component_scores={"dense_score": float(scores[index])},
            )
            for rank, index in enumerate(candidate_indices, start=1)
        ]
