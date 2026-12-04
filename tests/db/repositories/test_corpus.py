import numpy as np
import pytest

from mimicbot.db.repositories.sqlalchemy import SqlAlchemyCorpusRepository
from mimicbot.dto import CorpusEntry


@pytest.fixture
def repo(session):
    return SqlAlchemyCorpusRepository(session)


async def test_dedup_and_vectors(repo):
    e1, e2 = CorpusEntry("export", 1, "де ти", "тут"), CorpusEntry("export", 2, "як ти", "норм")
    assert await repo.add_entries([e1, e2]) == 2 and await repo.add_entries([e1]) == 0
    await repo.set_vectors([(e1.source, e1.msg_id)], np.ones((1, 4), np.float32))
    assert [e.msg_id for e in await repo.without_vectors()] == [e2.msg_id]
    entries, mat = await repo.with_vectors()
    assert entries == [e1] and mat.shape == (1, 4) and mat.dtype == np.float32


async def test_with_vectors_empty(repo):
    entries, mat = await repo.with_vectors()
    assert entries == [] and mat.shape == (0, 0)


async def test_add_entries_large_batch(repo):  # Review Focus 2
    entries = [CorpusEntry("extra", i, "c", "r") for i in range(10_000)]
    assert await repo.add_entries(entries) == 10_000
    assert await repo.add_entries(entries[:10]) == 0
