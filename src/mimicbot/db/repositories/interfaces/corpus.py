from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence

import numpy as np

from mimicbot.dto import CorpusEntry


class CorpusRepository(ABC):
    """The persona's past answers with their context, keyed by (source, msg_id), plus embeddings."""

    @abstractmethod
    async def add_entries(self, entries: Iterable[CorpusEntry]) -> int:
        """Insert new entries, skip ones already stored. Returns how many were new."""

    @abstractmethod
    async def without_vectors(self) -> list[CorpusEntry]:
        """Entries still waiting for an embedding, ordered by (source, msg_id)."""

    @abstractmethod
    async def set_vectors(self, keys: Sequence[tuple[str, int]], vectors: np.ndarray) -> None:
        """Store one float32 vector per `(source, msg_id)` key, in the same order."""

    @abstractmethod
    async def with_vectors(self) -> tuple[list[CorpusEntry], np.ndarray]:
        """Entries that have a vector and the matching `(n, dim)` float32 matrix;
        `([], zeros((0, 0)))` when there are none."""
