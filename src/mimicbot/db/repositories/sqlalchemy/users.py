from datetime import datetime

from mimicbot.db.models import UserModel, to_unix
from mimicbot.db.repositories.interfaces import UserRepository
from mimicbot.db.repositories.sqlalchemy.base import SqlAlchemyRepository
from mimicbot.db.repositories.sqlalchemy.mixins import UpsertMixin


class SqlAlchemyUserRepository(UpsertMixin, SqlAlchemyRepository, UserRepository):
    model = UserModel

    async def upsert(self, user_id: int, name: str, username: str | None, seen_at: datetime) -> None:
        row = {"user_id": user_id, "name": name, "username": username, "last_seen": to_unix(seen_at)}
        await self._upsert([row], ("name", "username", "last_seen"))
