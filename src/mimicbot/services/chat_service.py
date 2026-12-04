"""What the bot does with chat messages and admin commands. Knows nothing about aiogram:
handlers turn Telegram updates into calls on `ChatService`."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from typing import Protocol

from mimicbot.config import Settings
from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.dto import BotStatus, ChatMessage
from mimicbot.services.budget import RequestBudget
from mimicbot.services.reply_coordinator import ReplyCoordinator
from mimicbot.services.reply_service import ReplyService
from mimicbot.services.triggers import Trigger, TriggerInput, TriggerPolicy

log = logging.getLogger(__name__)


class Sender(Protocol):
    """Sends one message to Telegram and returns it as the bot's ChatMessage."""

    async def send(self, chat_id: int, text: str, reply_to: int | None) -> ChatMessage: ...


class ChatService:
    def __init__(
        self,
        uow: UnitOfWorkFactory,
        settings: Settings,
        policy: TriggerPolicy,
        replies: ReplyService,
        budget: RequestBudget,
        sender: Sender,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.uow = uow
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
        async with self.uow() as uow:
            await uow.messages.add(chat_id, msg)
            if msg.user_id is not None:
                await uow.users.upsert(msg.user_id, msg.name, msg.username, msg.date)
            await uow.commit()
            enabled = await uow.state.is_enabled()
            last_reply_at = await uow.state.last_reply_at(chat_id)
        if not enabled:
            return
        trigger = self._detect(msg, reply_to_user_id, private, last_reply_at)
        if trigger is None:
            return
        log.info("trigger %s on message %s from %s", trigger, msg.message_id, msg.name)
        await self.coordinator.submit(msg, trigger, partial(self._reply, chat_id))

    async def is_enabled(self) -> bool:
        async with self.uow() as uow:
            return await uow.state.is_enabled()

    async def set_enabled(self, enabled: bool) -> None:
        async with self.uow() as uow:
            await uow.state.set_enabled(enabled)
            await uow.commit()

    async def status(self) -> BotStatus:
        async with self.uow() as uow:
            enabled = await uow.state.is_enabled()
            stored = await uow.messages.count(self.settings.group_chat_id)
        return BotStatus(
            enabled=enabled,
            model=self.settings.llm_model,
            chance=self.settings.random_reply_chance,
            used=await self.budget.used(self.now().date()),
            limit=self.settings.daily_request_budget,
            stored=stored,
        )

    def _detect(
        self,
        msg: ChatMessage,
        reply_to_user_id: int | None,
        private: bool,
        last_reply_at: datetime | None,
    ) -> Trigger | None:
        if private:
            return Trigger.MENTION  # owner testing: always answer
        inp = TriggerInput(text=msg.text, reply_to_user_id=reply_to_user_id, from_bot=msg.is_bot)
        return self.policy.detect(inp, self.now(), last_reply_at)

    async def _reply(self, chat_id: int, msg: ChatMessage, trigger: Trigger) -> None:
        """Generate the answer and send it as separate messages, the first as a reply. Nothing
        is held open while generating or sending; each sent part is stored right after."""
        parts = await self.replies.generate(chat_id, msg, trigger)
        for index, part in enumerate(parts):
            sent = await self.sender.send(chat_id, part, reply_to=msg.message_id if index == 0 else None)
            async with self.uow() as uow:
                await uow.messages.add(chat_id, sent)
                await uow.state.set_last_reply_at(chat_id, self.now())
                await uow.commit()
