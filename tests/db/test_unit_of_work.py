from datetime import UTC, datetime, timedelta

import pytest

from mimicbot.db.repositories import (
    CorpusRepository,
    MessageRepository,
    NoteRepository,
    StateRepository,
    UserRepository,
)
from mimicbot.db.unit_of_work import UnitOfWork
from mimicbot.dto import ChatMessage

T0 = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)


def msg(mid, user_id=1, text="hi"):
    return ChatMessage(mid, user_id, f"user{user_id}", None, text, None, T0 + timedelta(seconds=mid))


async def test_commit_persists(uow):
    async with uow() as u:
        await u.messages.add(-1, msg(1))
        await u.commit()
    async with uow() as u:
        assert await u.messages.count(-1) == 1


async def test_leaving_without_commit_rolls_back(uow):
    async with uow() as u:
        await u.messages.add(-1, msg(1))
        await u.notes.set(1, "n")
    async with uow() as u:
        assert await u.messages.count(-1) == 0 and await u.notes.get(1) is None


async def test_exception_rolls_back(uow):
    with pytest.raises(RuntimeError, match="boom"):
        async with uow() as u:
            await u.messages.add(-1, msg(1))
            raise RuntimeError("boom")
    async with uow() as u:
        assert await u.messages.count(-1) == 0


async def test_repositories_implement_interfaces(uow):
    async with uow() as u:
        assert isinstance(u.messages, MessageRepository) and isinstance(u.users, UserRepository)
        assert isinstance(u.notes, NoteRepository) and isinstance(u.corpus, CorpusRepository)
        assert isinstance(u.state, StateRepository) and isinstance(u, UnitOfWork)
