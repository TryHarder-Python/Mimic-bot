from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from mimicbot.db.models import UserModel, to_unix
from mimicbot.db.repositories.sqlalchemy import SqlAlchemyUserRepository

T0 = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)


async def test_upsert_updates_name_username_last_seen(session):
    repo = SqlAlchemyUserRepository(session)
    await repo.upsert(1, "Марко", None, T0)
    await repo.upsert(1, "Марко К", "marko", T0 + timedelta(days=1))
    row = await session.scalar(
        select(UserModel).filter_by(user_id=1).execution_options(populate_existing=True))
    assert (row.name, row.username, row.last_seen) == ("Марко К", "marko", to_unix(T0 + timedelta(days=1)))
