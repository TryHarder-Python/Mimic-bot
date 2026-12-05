from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from mimicbot.db.models import SettingModel
from mimicbot.db.repositories.sqlalchemy import StateSqlAlchemyRepository

T = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


@pytest.fixture
def repo(session):
    return StateSqlAlchemyRepository(session)


async def test_enabled_defaults_on_and_toggles(repo, session):  # Review Focus 3: same session
    assert await repo.is_enabled()
    await repo.set_enabled(False)
    # something else in this session holds the row, so the session keeps its copy with "0"
    cached = await session.scalar(select(SettingModel).filter_by(key="enabled"))
    assert cached.value == "0" and not await repo.is_enabled()
    await repo.set_enabled(True)
    assert await repo.is_enabled()


async def test_last_reply_at_per_chat(repo):
    assert await repo.last_reply_at(-1) is None
    await repo.set_last_reply_at(-1, T)
    assert await repo.last_reply_at(-1) == T and await repo.last_reply_at(-2) is None


async def test_unparsable_last_reply_at_is_none(repo, session):
    session.add(SettingModel(key="last_bot_reply_at:-1", value="garbage"))
    await session.flush()
    assert await repo.last_reply_at(-1) is None


async def test_budget_counter_per_day(repo):
    d = date(2026, 11, 18)
    assert await repo.budget_used(d) == 0
    assert await repo.increment_budget(d) == 1 and await repo.increment_budget(d) == 2
    assert await repo.budget_used(d) == 2 and await repo.budget_used(date(2026, 11, 19)) == 0


async def test_profile(repo):
    assert await repo.profile() is None
    await repo.set_profile("text")
    assert await repo.profile() == "text"


async def test_key_formats_unchanged(repo, session):
    await repo.set_enabled(False)
    await repo.set_last_reply_at(-5, T)
    await repo.increment_budget(date(2026, 11, 18))
    await repo.set_profile("p")
    rows = dict((await session.execute(select(SettingModel.key, SettingModel.value))).all())
    assert rows == {
        "enabled": "0",
        "last_bot_reply_at:-5": T.isoformat(),
        "budget:2026-11-18": "1",
        "persona_profile": "p",
    }
