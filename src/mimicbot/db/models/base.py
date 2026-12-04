from datetime import UTC, datetime
from typing import ClassVar

from sqlalchemy import BigInteger, Integer, MetaData
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Named constraints, so later migrations can find and drop them (SQLite batch mode needs names).
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Every table gets an auto-assigned `id` primary key. What identifies a row in our data
    (a Telegram message, a settings key…) is the model's `natural_key`, a unique constraint."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    # SQLite assigns ids only to a column declared exactly `INTEGER PRIMARY KEY`; Postgres gets BIGINT.
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, sort_order=-1
    )

    natural_key: ClassVar[tuple[str, ...]]


def to_unix(dt: datetime) -> int:
    return int(dt.timestamp())


def from_unix(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, UTC)
