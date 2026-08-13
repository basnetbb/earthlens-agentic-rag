"""Replaceable cross-encoder reranking adapters."""

from typing import Protocol

import numpy as np


class DocumentReranker(Protocol):
    """Score query/passage pairs with raw relevance values, not probabilities."""

    model_id: str
    revision: str

    def score(self, query: str, passages: list[str]) -> list[float]: ...

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]: ...


class SentenceTransformerCrossEncoder:
    """Lazy CPU cross-encoder backed by sentence-transformers."""

    def __init__(
        self, *, model_id: str, revision: str, batch_size: int, max_length: int = 256
    ) -> None:
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise RuntimeError(
                "reranking requires the models extra: uv sync --extra models"
            ) from exc
        self.model_id = model_id
        self.revision = revision
        self.batch_size = batch_size
        self.max_length = max_length
        self._model = CrossEncoder(
            model_id,
            revision=revision,
            device="cpu",
            max_length=max_length,
        )

    def score(self, query: str, passages: list[str]) -> list[float]:
        return self.score_pairs([(query, passage) for passage in passages])

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        if not pairs:
            return []
        values = self._model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        scores = np.asarray(values, dtype=np.float32).reshape(-1)
        return [float(score) for score in scores]
