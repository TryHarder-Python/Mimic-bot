import pytest
from sqlalchemy import select

from mimicbot.db.models import PeopleNoteModel
from mimicbot.db.repositories.sqlalchemy import NoteSqlAlchemyRepository


@pytest.fixture
def repo(session):
    return NoteSqlAlchemyRepository(session)


async def test_notes_for_users(repo):
    await repo.set(1, "a")
    await repo.set(2, "b")
    assert await repo.for_users([1, 2, 3]) == {1: "a", 2: "b"}
    assert await repo.get(1) == "a" and await repo.get(3) is None and await repo.for_users([]) == {}


async def test_note_set_twice_in_one_session(repo, session):  # Review Focus 3
    await repo.set(1, "a")
    # something else in this session holds the row, so the session keeps its copy with "a"
    cached = await session.scalar(select(PeopleNoteModel).filter_by(user_id=1))
    assert cached.note == "a"
    await repo.set(1, "b")
    assert await repo.get(1) == "b"
