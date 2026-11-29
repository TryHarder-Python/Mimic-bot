"""What the bot does with chat messages and admin commands. Knows nothing about aiogram:
handlers turn Telegram updates into calls on `ChatService`."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Protocol

from mimicbot.budget import RequestBudget
from mimicbot.config import Settings
from mimicbot.db import Database
from mimicbot.models import ChatMessage
from mimicbot.reply_service import ReplyCoordinator, ReplyService
from mimicbot.triggers import Trigger, TriggerInput, TriggerPolicy

log = logging.getLogger(__name__)

ENABLED_KEY = "enabled"  # "0" after /mimic_off; missing or "1" = on


def last_reply_key(chat_id: int) -> str:
    """Settings key with the ISO time of the bot's last message in this chat (random-reply cooldown)."""
    return f"last_bot_reply_at:{chat_id}"


class Sender(Protocol):
    """Sends one message to Telegram and returns it as the bot's ChatMessage."""

    async def send(self, chat_id: int, text: str, reply_to: int | None) -> ChatMessage: ...


@dataclass(frozen=True)
class BotStatus:
    enabled: bool
    model: str
    chance: float
    used: int
    limit: int
    stored: int


class ChatService:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        policy: TriggerPolicy,
        replies: ReplyService,
        budget: RequestBudget,
        sender: Sender,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.db = db
        self.settings = settings
        self.policy = policy
        self.replies = replies
        self.budget = budget
        self.sender = sender
        self.now = now
        self.coordinator = ReplyCoordinator()

    async def handle_message(
        self, chat_id: int, msg: ChatMessage, *, reply_to_user_id: int | None, private: bool
    ) -> None:
        """Store the message, then answer it if it triggers Ostap. `reply_to_user_id` is the
        author of the message `msg` replies to; `private` means the owner's private chat."""
        if not msg.text:  # joins, pins and other service events
            return
        self._remember(chat_id, msg)
        if not self.is_enabled():
            return
        trigger = self._detect(chat_id, msg, reply_to_user_id, private)
        if trigger is None:
            return
        log.info("trigger %s on message %s from %s", trigger, msg.message_id, msg.name)
        await self.coordinator.submit(msg, trigger, partial(self._reply, chat_id))

    def is_enabled(self) -> bool:
        return self.db.get_setting(ENABLED_KEY) != "0"

    def set_enabled(self, enabled: bool) -> None:
        self.db.set_setting(ENABLED_KEY, "1" if enabled else "0")

    def status(self) -> BotStatus:
        return BotStatus(
            enabled=self.is_enabled(),
            model=self.settings.llm_model,
            chance=self.settings.random_reply_chance,
            used=self.budget.used(self.now().date()),
            limit=self.settings.daily_request_budget,
            stored=self.db.count_messages(self.settings.group_chat_id),
        )

    def _remember(self, chat_id: int, msg: ChatMessage) -> None:
        self.db.add_message(chat_id, msg)
        if msg.user_id is not None:
            self.db.upsert_user(msg.user_id, msg.name, msg.username, msg.date)

    def _detect(
        self,
        chat_id: int,
        msg: ChatMessage,
        reply_to_user_id: int | None,
        private: bool,
    ) -> Trigger | None:
        if private:
            return Trigger.MENTION  # owner testing: always answer
        inp = TriggerInput(text=msg.text, reply_to_user_id=reply_to_user_id, from_bot=msg.is_bot)
        return self.policy.detect(inp, self.now(), self._last_reply_at(chat_id))

    def _last_reply_at(self, chat_id: int) -> datetime | None:
        raw = self.db.get_setting(last_reply_key(chat_id))
        try:
            return datetime.fromisoformat(raw) if raw else None
        except ValueError:
            return None

    async def _reply(self, chat_id: int, msg: ChatMessage, trigger: Trigger) -> None:
        """Generate the answer and send it as separate messages, the first as a reply."""
        parts = await self.replies.generate(chat_id, msg, trigger)
        for index, part in enumerate(parts):
            sent = await self.sender.send(chat_id, part, reply_to=msg.message_id if index == 0 else None)
            self.db.add_message(chat_id, sent)
            self.db.set_setting(last_reply_key(chat_id), self.now().isoformat())
