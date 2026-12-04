import numpy as np

from mimicbot.db.database import Database
from mimicbot.llm.embeddings import Embedder, top_k
from mimicbot.dto import CorpusEntry


class Retriever:
    """Finds Ostap's past answers to situations similar to the current one."""

    def __init__(self, db: Database, embedder: Embedder) -> None:
        self.db = db
        self.embedder = embedder
        self._entries: list[CorpusEntry] | None = None
        self._matrix = np.zeros((0, 0), dtype=np.float32)

    def reload(self) -> None:
        self._entries, self._matrix = self.db.corpus_with_vectors()

    def search(self, query: str, k: int) -> list[CorpusEntry]:
        if self._entries is None:
            self.reload()
        if not self._entries:
            return []
        query_vec = self.embedder.embed([query])[0]
        return [self._entries[i] for i in top_k(query_vec, self._matrix, k)]
