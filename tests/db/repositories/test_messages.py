from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from mimicbot.db.models import MessageModel
from mimicbot.db.repositories.sqlalchemy import MessageSqlAlchemyRepository
from mimicbot.dto import ChatMessage

T0 = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)


def msg(mid, user_id=1, text="hi", reply_to=None, is_bot=False):
    return ChatMessage(mid, user_id, f"user{user_id}", None, text, reply_to, T0 + timedelta(seconds=mid), is_bot)


@pytest.fixture
def repo(session):
    return MessageSqlAlchemyRepository(session)


async def test_recent_order_and_limit(repo):
    await repo.add_many(-1, [msg(i) for i in range(1, 6)])
    assert [m.message_id for m in await repo.recent(-1, 3)] == [3, 4, 5]
    assert await repo.count(-1) == 5 and await repo.count(-2) == 0


async def test_recent_up_to(repo):
    await repo.add_many(-1, [msg(i) for i in range(1, 6)])
    assert [m.message_id for m in await repo.recent(-1, 2, up_to=3)] == [2, 3]


async def test_roundtrip_keeps_fields(repo):
    original = ChatMessage(7, 99, "Бот", "mimic_bot", "йо", 3, T0, is_bot=True)
    await repo.add(-1, original)
    got = await repo.get(-1, 7)
    assert got == original and got.date.tzinfo is not None
    assert await repo.get(-1, 8) is None


async def test_add_replaces_same_message_and_keeps_id(repo, session):
    await repo.add(-1, msg(1, text="old"))
    first_id = await session.scalar(select(MessageModel.id))
    await repo.add(-1, msg(1, text="new"))
    assert await repo.count(-1) == 1 and (await repo.get(-1, 1)).text == "new"
    assert await session.scalar(select(MessageModel.id)) == first_id


async def test_ids_are_assigned(repo, session):
    await repo.add_many(-1, [msg(1), msg(2)])
    assert sorted(await session.scalars(select(MessageModel.id))) == [1, 2]


async def test_telegram_ids_beyond_32_bits(repo):  # the Postgres column types: test_migrations.py
    big = ChatMessage(2_147_483_648, 7_000_000_000, "X", None, "hi", None, T0)
    await repo.add(-1001234567890, big)
    assert await repo.get(-1001234567890, 2_147_483_648) == big


async def test_add_many_large_batch(repo):  # Review Focus 2
    await repo.add_many(-1, [msg(i) for i in range(1, 5001)])
    assert await repo.count(-1) == 5000


async def test_add_many_empty_is_noop(repo):
    await repo.add_many(-1, [])
    assert await repo.count(-1) == 0
