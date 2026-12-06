"""What the bot does with chat messages and admin commands. Knows nothing about aiogram:
handlers turn Telegram updates into calls on `ChatService`."""

import asyncio
import itertools
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Protocol

from mimicbot.config import Settings
from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.dto import BotStatus, ChatMessage
from mimicbot.services.address_check import AddressCheck
from mimicbot.services.budget import RequestBudget
from mimicbot.services.reply_coordinator import ReplyCoordinator
from mimicbot.services.reply_service import ReplyService
from mimicbot.services.triggers import Trigger, TriggerInput, TriggerPolicy

log = logging.getLogger(__name__)


class Sender(Protocol):
    """Sends one message to Telegram and returns it as the bot's ChatMessage."""

    async def send(self, chat_id: int, text: str, reply_to: int | None) -> ChatMessage: ...


@dataclass
class _Burst:
    """Messages one person sends in a row that may be aimed at the persona (context replies)."""

    generation: int  # bumped by each message; a waiter whose number is stale gives up
    started: int  # tick when the first message arrived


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
        address_check: AddressCheck | None = None,  # None when context replies are off
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self.uow = uow
        self.settings = settings
        self.policy = policy
        self.replies = replies
        self.budget = budget
        self.sender = sender
        self.now = now
        self.address_check = address_check
        self.sleep = sleep
        self.coordinator = ReplyCoordinator()
        # Context replies, per (chat_id, sender id). Ticks order events without the clock.
        self._ticks = itertools.count()
        self._bursts: dict[tuple[int, int | None], _Burst] = {}
        self._answered: dict[tuple[int, int | None], int] = {}  # tick of the bot's latest answer to them

    async def handle_message(
        self, chat_id: int, msg: ChatMessage, *, reply_to_user_id: int | None, private: bool
    ) -> None:
        """Store the message, then answer it if it triggers the bot. `reply_to_user_id` is the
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
        trigger = self._detect(chat_id, msg, reply_to_user_id, private, last_reply_at)
        if trigger is None:
            return
        log.info("trigger %s on message %s from %s", trigger, msg.message_id, msg.name)
        key = (chat_id, msg.user_id)
        if trigger is Trigger.CONTEXT:
            started = await self._wait_for_burst_end(key)
            if started is None:
                return  # a newer message from this sender, or their direct trigger, took over
            run = partial(self._reply_to_burst, chat_id, started)
        else:
            if trigger.is_direct:
                self._bursts.pop(key, None)  # answered right away; their waiting burst is dropped
            run = partial(self._reply, chat_id)
        await self.coordinator.submit(msg, trigger, run)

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
            context_replies=self.settings.context_replies,
        )

    def _detect(
        self,
        chat_id: int,
        msg: ChatMessage,
        reply_to_user_id: int | None,
        private: bool,
        last_reply_at: datetime | None,
    ) -> Trigger | None:
        if private:
            return Trigger.MENTION  # owner testing: always answer
        inp = TriggerInput(
            text=msg.text,
            reply_to_user_id=reply_to_user_id,
            from_bot=msg.is_bot,
            from_user_id=msg.user_id,
        )
        trigger = self.policy.detect(inp, self.now(), last_reply_at)
        continues_burst = (chat_id, msg.user_id) in self._bursts and reply_to_user_id in (None, msg.user_id)
        if trigger is None and continues_burst:
            return Trigger.CONTEXT  # a started burst goes on even after the window closed
        return trigger

    async def _wait_for_burst_end(self, key: tuple[int, int | None]) -> int | None:
        """Wait until the sender has been quiet for `context_burst_seconds`. Returns the tick the
        burst started at, or None if a newer message from them (or their direct trigger) took over.
        No Unit of Work is open here: other handlers keep writing while we wait."""
        burst = self._bursts.get(key)
        if burst is None:
            burst = self._bursts[key] = _Burst(generation=0, started=next(self._ticks))
        burst.generation += 1
        mine = burst.generation
        await self.sleep(self.settings.context_burst_seconds)
        if self._bursts.get(key) is not burst or burst.generation != mine:
            return None
        del self._bursts[key]
        return burst.started

    async def _reply_to_burst(self, chat_id: int, started: int, msg: ChatMessage, trigger: Trigger) -> None:
        """Answer the last message of a burst, unless the bot already answered this sender after
        the burst started, or the model says it is not aimed at the persona."""
        if self._answered.get((chat_id, msg.user_id), -1) > started:
            log.info("context burst from %s skipped: already answered", msg.name)
            return
        async with self.uow() as uow:  # /mimic_off may have come while the burst was waiting
            enabled = await uow.state.is_enabled()
        if not enabled:
            log.info("context burst from %s dropped: bot switched off", msg.name)
            return
        if not await self.address_check.is_addressed(chat_id, msg):
            return
        await self._reply(chat_id, msg, trigger)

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
            if msg.user_id is not None:
                self._answered[(chat_id, msg.user_id)] = next(self._ticks)
