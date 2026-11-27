"""Test doubles shared by several test modules."""
import zlib
from collections.abc import Sequence

import numpy as np


class FakeEmbedder:
    """Deterministic bag-of-words vectors: same words (any order) → same vector."""

    dim = 64

    def __init__(self, *args, **kwargs) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        self.calls.append(list(texts))
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in text.lower().split():
                out[row, zlib.crc32(word.encode()) % self.dim] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1.0, norms)


class FakeLLM:
    """Returns `response` every time, or walks through `side_effects` (exceptions are raised)."""

    def __init__(self, response: str = "", side_effects: list | None = None, *args, **kwargs) -> None:
        self.response = response
        self.side_effects = list(side_effects) if side_effects is not None else None
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        result = self.side_effects.pop(0) if self.side_effects is not None else self.response
        if isinstance(result, BaseException):
            raise result
        return result


class FakeRetriever:
    def __init__(self, results=None) -> None:
        self.results = list(results or [])
        self.queries: list[tuple[str, int]] = []

    def search(self, query: str, k: int):
        self.queries.append((query, k))
        return self.results[:k]
