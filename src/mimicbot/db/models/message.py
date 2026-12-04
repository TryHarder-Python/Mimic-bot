from typing import ClassVar

from sqlalchemy import BigInteger, Boolean, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from mimicbot.db.models.base import Base, from_unix
from mimicbot.dto import ChatMessage


class MessageModel(Base):
    __tablename__ = "messages"
    natural_key: ClassVar[tuple[str, ...]] = ("chat_id", "message_id")
    __table_args__ = (UniqueConstraint(*natural_key),)

    chat_id: Mapped[int] = mapped_column(BigInteger)
    message_id: Mapped[int] = mapped_column(BigInteger)
    user_id: Mapped[int | None] = mapped_column(BigInteger)
    name: Mapped[str] = mapped_column(Text)
    username: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    reply_to: Mapped[int | None] = mapped_column(BigInteger)
    date: Mapped[int] = mapped_column(BigInteger)  # Unix seconds, UTC
    is_bot: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    def to_dto(self) -> ChatMessage:
        return ChatMessage(
            message_id=self.message_id,
            user_id=self.user_id,
            name=self.name,
            username=self.username,
            text=self.text,
            reply_to=self.reply_to,
            date=from_unix(self.date),
            is_bot=self.is_bot,
        )
