import numpy as np

from mimicbot.embeddings import top_k
from mimicbot.models import CorpusEntry
from mimicbot.retriever import Retriever
from tests.fakes import FakeEmbedder


def test_top_k_orders_by_cosine():
    m = np.array([[1, 0], [0, 1], [0.7, 0.7]], dtype=np.float32)
    m /= np.linalg.norm(m, axis=1, keepdims=True)
    assert top_k(np.array([1, 0], dtype=np.float32), m, 2) == [0, 2]


def test_top_k_empty():
    assert top_k(np.ones(3), np.zeros((0, 0), np.float32), 5) == []


def test_retriever_finds_similar(db):
    entries = [CorpusEntry("export", i, ctx, f"r{i}") for i, ctx in
               enumerate(["де пиво", "коли матч", "привіт усім"], start=1)]
    db.add_corpus_entries(entries)
    emb = FakeEmbedder()
    db.set_corpus_vectors([(e.source, e.msg_id) for e in entries], emb.embed([e.context for e in entries]))
    assert Retriever(db, FakeEmbedder()).search("пиво де", 1)[0].context == "де пиво"


def test_retriever_empty_corpus(db):
    emb = FakeEmbedder()
    assert Retriever(db, emb).search("x", 3) == []
    assert emb.calls == []  # nothing to compare against → don't embed
