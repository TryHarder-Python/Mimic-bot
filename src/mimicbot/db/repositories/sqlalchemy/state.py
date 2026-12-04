from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import Integer, Text, cast

from mimicbot.db.models import SettingModel
from mimicbot.db.repositories.interfaces import StateRepository
from mimicbot.db.repositories.sqlalchemy.base import SqlAlchemyRepository
from mimicbot.db.repositories.sqlalchemy.mixins import GetByMixin, UpsertMixin


class StateKey(StrEnum):
    """Keys in the `settings` table. Per-chat and per-day keys add `:<chat_id>` / `:<day>`."""

    ENABLED = "enabled"  # "0" after /mimic_off; missing or "1" = on
    PERSONA_PROFILE = "persona_profile"
    LAST_BOT_REPLY_AT = "last_bot_reply_at"  # ISO time of the bot's last message in a chat
    BUDGET = "budget"  # LLM requests made on a day (UTC)


def _last_reply_key(chat_id: int) -> str:
    return f"{StateKey.LAST_BOT_REPLY_AT}:{chat_id}"


def _budget_key(day: date) -> str:
    return f"{StateKey.BUDGET}:{day.isoformat()}"


class SqlAlchemyStateRepository(
    GetByMixin[SettingModel],
    UpsertMixin,
    SqlAlchemyRepository,
    StateRepository,
):
    model = SettingModel

    async def is_enabled(self) -> bool:
        return await self._value(StateKey.ENABLED) != "0"

    async def set_enabled(self, enabled: bool) -> None:
        await self._set(StateKey.ENABLED, "1" if enabled else "0")

    async def last_reply_at(self, chat_id: int) -> datetime | None:
        raw = await self._value(_last_reply_key(chat_id))
        try:
            return datetime.fromisoformat(raw) if raw else None
        except ValueError:
            return None

    async def set_last_reply_at(self, chat_id: int, at: datetime) -> None:
        await self._set(_last_reply_key(chat_id), at.isoformat())

    async def budget_used(self, day: date) -> int:
        return int(await self._value(_budget_key(day)) or "0")

    async def increment_budget(self, day: date) -> int:
        value = SettingModel.__table__.c.value
        stmt = self._insert().values(key=_budget_key(day), value="1")
        stmt = stmt.on_conflict_do_update(
            index_elements=list(SettingModel.natural_key),
            # the column is TEXT: count as an integer, store as text (Postgres won't cast implicitly)
            set_={"value": cast(cast(value, Integer) + 1, Text)},
        ).returning(value)
        return int((await self.session.execute(stmt)).scalar_one())

    async def profile(self) -> str | None:
        return await self._value(StateKey.PERSONA_PROFILE)

    async def set_profile(self, text: str) -> None:
        await self._set(StateKey.PERSONA_PROFILE, text)

    async def _value(self, key: str) -> str | None:
        row = await self._get_by(key=key)
        return row.value if row else None

    async def _set(self, key: str, value: str) -> None:
        await self._upsert([{"key": key, "value": value}], ("value",))
