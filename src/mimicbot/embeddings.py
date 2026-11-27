from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """float32 `(n, dim)`, every row L2-normalised."""
        ...


def _normalise(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    return matrix / np.where(norms == 0, 1.0, norms)


class FastEmbedder:
    """Local ONNX embeddings via fastembed. The model is downloaded into `cache_dir`
    on first use (~1 GB for the default multilingual mpnet)."""

    def __init__(self, model_name: str, cache_dir: Path) -> None:
        from fastembed import TextEmbedding  # heavy import, only when really used

        self._model = TextEmbedding(model_name, cache_dir=str(cache_dir))

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        vectors = np.array(list(self._model.embed(list(texts))), dtype=np.float32)
        return _normalise(vectors)


def top_k(query: np.ndarray, matrix: np.ndarray, k: int) -> list[int]:
    """Row indices of `matrix` most similar (cosine) to `query`, best first."""
    if matrix.size == 0 or k <= 0:
        return []
    scores = _normalise(np.asarray(matrix, dtype=np.float32)) @ _normalise(np.asarray(query, dtype=np.float32))
    order = np.argsort(-scores, kind="stable")
    return [int(i) for i in order[:k]]
