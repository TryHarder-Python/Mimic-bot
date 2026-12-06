from collections.abc import Iterable

from sqlalchemy import func, select

from mimicbot.db.models import MessageModel, to_unix
from mimicbot.db.repositories.interfaces import MessageRepository
from mimicbot.db.repositories.sqlalchemy.base import SqlAlchemyRepository
from mimicbot.db.repositories.sqlalchemy.mixins import GetByMixin, UpsertMixin
from mimicbot.dto import ChatMessage

_UPDATE_COLUMNS = ("user_id", "name", "username", "text", "reply_to", "date", "is_bot")


def _row(chat_id: int, msg: ChatMessage) -> dict[str, object]:
    return {
        "chat_id": chat_id,
        "message_id": msg.message_id,
        "user_id": msg.user_id,
        "name": msg.name,
        "username": msg.username,
        "text": msg.text,
        "reply_to": msg.reply_to,
        "date": to_unix(msg.date),
        "is_bot": msg.is_bot,
    }


class MessageSqlAlchemyRepository(
    GetByMixin[MessageModel],
    UpsertMixin,
    SqlAlchemyRepository,
    MessageRepository,
):
    model = MessageModel

    async def add(self, chat_id: int, msg: ChatMessage) -> None:
        await self.add_many(chat_id, [msg])

    async def add_many(self, chat_id: int, msgs: Iterable[ChatMessage]) -> None:
        await self._upsert([_row(chat_id, m) for m in msgs], _UPDATE_COLUMNS)

    async def recent(self, chat_id: int, limit: int, up_to: int | None = None) -> list[ChatMessage]:
        stmt = select(MessageModel).where(MessageModel.chat_id == chat_id)
        if up_to is not None:
            stmt = stmt.where(MessageModel.message_id <= up_to)
        stmt = stmt.order_by(MessageModel.message_id.desc()).limit(limit)
        rows = (await self.session.scalars(stmt)).all()
        return [row.to_dto() for row in reversed(rows)]

    async def get(self, chat_id: int, message_id: int) -> ChatMessage | None:
        row = await self._get_by(chat_id=chat_id, message_id=message_id)
        return row.to_dto() if row else None

    async def count(self, chat_id: int) -> int:
        stmt = select(func.count()).select_from(MessageModel).where(MessageModel.chat_id == chat_id)
        return await self.session.scalar(stmt)
