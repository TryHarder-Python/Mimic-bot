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
        """Someone is talking to the persona (vs. the bot butting in on its own)."""
        return self is not Trigger.RANDOM


@dataclass(frozen=True)
class TriggerInput:
    text: str
    reply_to_user_id: int | None  # author of the replied-to message
    from_bot: bool


_NEVER = re.compile(r"(?!)")


def build_name_pattern(stems: Sequence[str], words: Sequence[str] = ()) -> re.Pattern:
    """`words` match only as whole words ("Sam" but not "same"); `stems` must start a word and
    may have any ending ("сем" matches "Семчику"). Neither: a pattern that never matches (an
    empty alternation would match every message)."""
    alternatives = [rf"{re.escape(w)}(?!\w)" for w in words] + [rf"{re.escape(s)}\w*" for s in stems]
    if not alternatives:
        return _NEVER
    return re.compile(rf"(?<!\w)({'|'.join(alternatives)})", re.IGNORECASE)


@dataclass(frozen=True)
class TriggerPolicy:
    bot_user_id: int
    bot_username: str | None
    namesake_ids: frozenset[int]  # members with the persona's name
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
        # A namesake is a different person: talking to them by name is not talking to us.
        if self.name_pattern.search(inp.text) and inp.reply_to_user_id not in self.namesake_ids:
            return Trigger.NAME
        cooled_down = last_bot_reply_at is None or now - last_bot_reply_at >= self.cooldown
        if cooled_down and rng() < self.random_chance:
            return Trigger.RANDOM
        return None
