from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select

from mimicbot.db.models import PeopleNoteModel, to_unix
from mimicbot.db.repositories.interfaces import NoteRepository
from mimicbot.db.repositories.sqlalchemy.base import SqlAlchemyRepository
from mimicbot.db.repositories.sqlalchemy.mixins import GetByMixin, UpsertMixin


class SqlAlchemyNoteRepository(
    GetByMixin[PeopleNoteModel],
    UpsertMixin,
    SqlAlchemyRepository,
    NoteRepository,
):
    model = PeopleNoteModel

    async def get(self, user_id: int) -> str | None:
        row = await self._get_by(user_id=user_id)
        return row.note if row else None

    async def set(self, user_id: int, note: str) -> None:
        row = {"user_id": user_id, "note": note, "updated_at": to_unix(datetime.now(UTC))}
        await self._upsert([row], ("note", "updated_at"))

    async def for_users(self, user_ids: Sequence[int]) -> dict[int, str]:
        if not user_ids:
            return {}
        stmt = select(PeopleNoteModel.user_id, PeopleNoteModel.note).where(
            PeopleNoteModel.user_id.in_(list(user_ids))
        )
        return {user_id: note for user_id, note in await self.session.execute(stmt)}
