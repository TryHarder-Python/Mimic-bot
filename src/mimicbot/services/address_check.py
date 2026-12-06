"""Asks the model whether a message is aimed at the persona. Used for context replies: messages that
come soon after the bot spoke but have no reply, @mention or name."""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime

from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.dto import ChatMessage
from mimicbot.llm.client import LLMClient, LLMError
from mimicbot.llm.prompt import build_address_check_messages, is_yes, prompt_line
from mimicbot.services.budget import RequestBudget
from mimicbot.services.triggers import Trigger

log = logging.getLogger(__name__)

CHECK_MESSAGES = 20  # chat lines the model sees, ending at the message being judged


class AddressCheck:
    """One yes/no LLM call per burst. Any failure, or an answer other than YES, means no."""

    def __init__(
        self,
        uow: UnitOfWorkFactory,
        llm: LLMClient,
        budget: RequestBudget,
        bot_user_id: int | None,
        persona_name: str,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self.uow = uow
        self.llm = llm
        self.budget = budget
        self.bot_user_id = bot_user_id
        self.persona_name = persona_name
        self.today = today

    async def is_addressed(self, chat_id: int, msg: ChatMessage) -> bool:
        today = self.today()
        if not await self.budget.allow(Trigger.CONTEXT, today):
            log.info("daily budget for context replies used up, skipping check on message %s", msg.message_id)
            return False

        async with self.uow() as uow:  # anchored at `msg`: the job may have waited in the queue
            window = await uow.messages.recent(chat_id, CHECK_MESSAGES, up_to=msg.message_id)
        by_id = {m.message_id: m for m in window}
        lines = [
            prompt_line(m, by_id.get(m.reply_to) if m.reply_to else None, self.bot_user_id, self.persona_name)
            for m in window
        ]

        await self.budget.record(today)
        try:
            answer = await self.llm.complete(build_address_check_messages(lines, msg.name, self.persona_name))
        except LLMError as exc:
            log.warning("context check on message %s failed, staying silent: %s", msg.message_id, exc)
            return False
        addressed = is_yes(answer)
        log.info("context check on message %s from %s: %s", msg.message_id, msg.name, "yes" if addressed else "no")
        return addressed
