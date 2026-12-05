import pytest

from mimicbot.db.repositories.sqlalchemy import NoteSqlAlchemyRepository


@pytest.fixture
def repo(session):
    return NoteSqlAlchemyRepository(session)


async def test_notes_for_users(repo):
    await repo.set(1, "a")
    await repo.set(2, "b")
    assert await repo.for_users([1, 2, 3]) == {1: "a", 2: "b"}
    assert await repo.get(1) == "a" and await repo.get(3) is None and await repo.for_users([]) == {}


async def test_note_set_twice_in_one_session(repo):  # Review Focus 3
    await repo.set(1, "a")
    assert await repo.get(1) == "a"
    await repo.set(1, "b")
    assert await repo.get(1) == "b"
