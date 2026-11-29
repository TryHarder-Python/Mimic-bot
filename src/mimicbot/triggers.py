import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class Trigger(StrEnum):
    REPLY_TO_BOT = "reply_to_bot"
    MENTION = "mention"
    NAME = "name"
    RANDOM = "random"

    @property
    def is_direct(self) -> bool:
        """Someone is talking to Ostap (vs. the bot butting in on its own)."""
        return self is not Trigger.RANDOM


@dataclass(frozen=True)
class TriggerInput:
    text: str
    reply_to_user_id: int | None  # author of the replied-to message
    from_bot: bool


def build_name_pattern(stems: Sequence[str]) -> re.Pattern:
    """Stems must start a word; any ending is allowed (остапа, остапу, остапчик…)."""
    alternatives = "|".join(re.escape(s) for s in stems)
    return re.compile(rf"(?<!\w)({alternatives})\w*", re.IGNORECASE)


@dataclass(frozen=True)
class TriggerPolicy:
    bot_user_id: int
    bot_username: str | None
    namesake_id: int
    name_pattern: re.Pattern
    random_chance: float
    cooldown: timedelta

    def mentions_bot(self, text: str) -> bool:
        return self.bot_username is not None and f"@{self.bot_username}".lower() in text.lower()

    def detect(
        self,
        inp: TriggerInput,
        now: datetime,
        last_bot_reply_at: datetime | None,
        rng: Callable[[], float] = random.random,
    ) -> Trigger | None:
        if inp.from_bot:
            return None
        if inp.reply_to_user_id == self.bot_user_id:
            return Trigger.REPLY_TO_BOT
        if self.mentions_bot(inp.text):
            return Trigger.MENTION
        # "Ostap 2" is a different person: talking to him by name is not talking to us.
        if self.name_pattern.search(inp.text) and inp.reply_to_user_id != self.namesake_id:
            return Trigger.NAME
        cooled_down = last_bot_reply_at is None or now - last_bot_reply_at >= self.cooldown
        if cooled_down and rng() < self.random_chance:
            return Trigger.RANDOM
        return None
