from typing import ClassVar

from sqlalchemy import BigInteger, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from mimicbot.db.models.base import Base


class UserModel(Base):
    __tablename__ = "users"
    natural_key: ClassVar[tuple[str, ...]] = ("user_id",)
    __table_args__ = (UniqueConstraint(*natural_key),)

    user_id: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str] = mapped_column(Text)
    username: Mapped[str | None] = mapped_column(Text)
    last_seen: Mapped[int] = mapped_column(BigInteger)  # Unix seconds, UTC
