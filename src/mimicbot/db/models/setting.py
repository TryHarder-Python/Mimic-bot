from typing import ClassVar

from sqlalchemy import Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from mimicbot.db.models.base import Base


class SettingModel(Base):
    """Bot state as key/value text (on/off switch, cooldowns, budget counters, profile).
    Not configuration: that comes from `Settings` only."""

    __tablename__ = "settings"
    natural_key: ClassVar[tuple[str, ...]] = ("key",)
    __table_args__ = (UniqueConstraint(*natural_key),)

    key: Mapped[str] = mapped_column(Text)
    value: Mapped[str] = mapped_column(Text)
