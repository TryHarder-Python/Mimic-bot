import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class QueueSlot(StrEnum):
    """Where a reply job waits while another one is in flight (see `ReplyCoordinator`)."""

    DIRECT = "direct"
    CONTEXT = "context"


class Trigger(StrEnum):
    REPLY_TO_BOT = "reply_to_bot"
    MENTION = "mention"
    NAME = "name"
    CONTEXT = "context"  # soon after the bot spoke; the model decides if it is aimed at the persona
    RANDOM = "random"

    @property
    def is_direct(self) -> bool:
        """Explicitly addressed (reply, @mention, name): may use the whole daily budget."""
        return self not in (Trigger.CONTEXT, Trigger.RANDOM)

    @property
    def queue_slot(self) -> QueueSlot | None:
        """The slot this job waits in while another reply is in flight; None = dropped."""
        if self.is_direct:
            return QueueSlot.DIRECT
        if self is Trigger.CONTEXT:
            return QueueSlot.CONTEXT
        return None


@dataclass(frozen=True)
class TriggerInput:
    text: str
    reply_to_user_id: int | None  # author of the replied-to message
    from_bot: bool
    from_user_id: int | None = None  # None for channel posts and anonymous admins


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
    context_window: timedelta | None = None  # None = context replies off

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
        if self._is_context_candidate(inp, now, last_bot_reply_at):
            return Trigger.CONTEXT
        cooled_down = last_bot_reply_at is None or now - last_bot_reply_at >= self.cooldown
        if cooled_down and rng() < self.random_chance:
            return Trigger.RANDOM
        return None

    def _is_context_candidate(self, inp: TriggerInput, now: datetime, last_bot_reply_at: datetime | None) -> bool:
        """The bot spoke at most `context_window` ago, and the message is not a reply to
        another person (a reply to the sender's own message is fine)."""
        return (
            self.context_window is not None
            and last_bot_reply_at is not None
            and now - last_bot_reply_at <= self.context_window
            and inp.from_user_id is not None
            and inp.reply_to_user_id in (None, inp.from_user_id)
        )
