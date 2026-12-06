import numpy as np

from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.dto import CorpusEntry
from mimicbot.llm.embeddings import Embedder, top_k


class Retriever:
    """Finds the persona's past answers to situations similar to the current one. The corpus is
    loaded once by `reload()`; `search` runs in a worker thread and never touches the DB."""

    def __init__(self, uow: UnitOfWorkFactory, embedder: Embedder) -> None:
        self.uow = uow
        self.embedder = embedder
        self._entries: list[CorpusEntry] = []
        self._matrix = np.zeros((0, 0), dtype=np.float32)

    async def reload(self) -> int:
        """Load the corpus entries that have vectors; returns how many."""
        async with self.uow() as uow:
            self._entries, self._matrix = await uow.corpus.with_vectors()
        return len(self._entries)

    def search(self, query: str, k: int) -> list[CorpusEntry]:
        if not self._entries:
            return []
        query_vec = self.embedder.embed([query])[0]
        return [self._entries[i] for i in top_k(query_vec, self._matrix, k)]
