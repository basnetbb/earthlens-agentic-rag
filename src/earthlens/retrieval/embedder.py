"""Replaceable document-embedding interfaces."""

from typing import Protocol

import numpy as np
import numpy.typing as npt

FloatMatrix = npt.NDArray[np.float32]


class DocumentEmbedder(Protocol):
    """Encode document or query text into normalized dense vectors."""

    model_id: str
    revision: str
    dimensions: int

    def encode(self, texts: list[str]) -> FloatMatrix: ...


class SentenceTransformerEmbedder:
    """Lazy CPU-compatible sentence-transformer adapter."""

    def __init__(self, *, model_id: str, revision: str, dimensions: int, batch_size: int) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "dense retrieval requires the models extra: uv sync --extra models"
            ) from exc

        self.model_id = model_id
        self.revision = revision
        self.dimensions = dimensions
        self.batch_size = batch_size
        self._model = SentenceTransformer(model_id, revision=revision, device="cpu")

    def encode(self, texts: list[str]) -> FloatMatrix:
        vectors = self._model.encode(
            texts,
            batch_size=self.batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.ndim != 2 or matrix.shape[1] != self.dimensions:
            raise ValueError(
                f"embedding model returned {matrix.shape}, expected (*, {self.dimensions})"
            )
        return matrix
