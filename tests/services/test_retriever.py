from mimicbot.dto import CorpusEntry
from mimicbot.services.retriever import Retriever
from tests.fakes import FakeEmbedder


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
