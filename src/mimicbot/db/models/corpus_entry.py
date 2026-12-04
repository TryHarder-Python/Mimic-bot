from typing import ClassVar

from sqlalchemy import BigInteger, LargeBinary, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from mimicbot.db.models.base import Base
from mimicbot.dto import CorpusEntry


class CorpusEntryModel(Base):
    __tablename__ = "persona_corpus"
    natural_key: ClassVar[tuple[str, ...]] = ("source", "msg_id")
    __table_args__ = (UniqueConstraint(*natural_key),)

    source: Mapped[str] = mapped_column(Text)
    msg_id: Mapped[int] = mapped_column(BigInteger)
    context: Mapped[str] = mapped_column(Text)
    reply: Mapped[str] = mapped_column(Text)
    vector: Mapped[bytes | None] = mapped_column(LargeBinary)  # float32 bytes

    def to_dto(self) -> CorpusEntry:
        return CorpusEntry(source=self.source, msg_id=self.msg_id, context=self.context, reply=self.reply)
