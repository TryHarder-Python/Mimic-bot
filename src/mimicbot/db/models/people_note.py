from typing import ClassVar

from sqlalchemy import BigInteger, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from mimicbot.db.models.base import Base


class PeopleNoteModel(Base):
    __tablename__ = "people_notes"
    natural_key: ClassVar[tuple[str, ...]] = ("user_id",)
    __table_args__ = (UniqueConstraint(*natural_key),)

    user_id: Mapped[int] = mapped_column(BigInteger)
    note: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[int] = mapped_column(BigInteger)  # Unix seconds, UTC
