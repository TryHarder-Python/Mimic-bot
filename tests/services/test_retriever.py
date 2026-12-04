from mimicbot.dto import CorpusEntry
from mimicbot.services.retriever import Retriever
from tests.fakes import FakeEmbedder


async def test_retriever_finds_similar(uow):
    entries = [CorpusEntry("export", i, ctx, f"r{i}") for i, ctx in
               enumerate(["де пиво", "коли матч", "привіт усім"], start=1)]
    emb = FakeEmbedder()
    async with uow() as u:
        await u.corpus.add_entries(entries)
        await u.corpus.set_vectors([(e.source, e.msg_id) for e in entries], emb.embed([e.context for e in entries]))
        await u.commit()
    retriever = Retriever(uow, FakeEmbedder())
    assert await retriever.reload() == 3
    assert retriever.search("пиво де", 1)[0].context == "де пиво"


async def test_retriever_empty_corpus(uow):
    emb = FakeEmbedder()
    retriever = Retriever(uow, emb)
    assert retriever.search("x", 3) == []  # not loaded yet: no DB access, no embedding
    assert await retriever.reload() == 0
    assert retriever.search("x", 3) == []
    assert emb.calls == []  # nothing to compare against → don't embed
