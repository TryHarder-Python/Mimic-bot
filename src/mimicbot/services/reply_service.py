import asyncio
import logging
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime

from mimicbot.config import Settings
from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.dto import ChatMessage, CorpusEntry
from mimicbot.llm.client import LLMClient, LLMError
from mimicbot.llm.persona import load_facts, load_profile
from mimicbot.llm.prompt import build_messages, format_line, split_reply
from mimicbot.services.budget import RequestBudget
from mimicbot.services.retriever import Retriever
from mimicbot.services.triggers import Trigger

log = logging.getLogger(__name__)

MAX_NOTES = 15
PERSONA_LABEL = "Ostap"  # how the bot's own past messages are shown to the model


class ReplyService:
    """Builds the prompt for one trigger message and turns the LLM answer into 0–3 messages.
    Returns [] whenever the bot should stay silent (budget, LLM error, empty output)."""

    def __init__(
        self,
        uow: UnitOfWorkFactory,
        retriever: Retriever,
        llm: LLMClient,
        budget: RequestBudget,
        settings: Settings,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
        bot_user_id: int | None = None,
    ) -> None:
        self.uow = uow
        self.retriever = retriever
        self.llm = llm
        self.budget = budget
        self.settings = settings
        self.today = today
        self.bot_user_id = bot_user_id

    async def generate(self, chat_id: int, msg: ChatMessage, trigger: Trigger) -> list[str]:
        today = self.today()
        if not await self.budget.allow(trigger, today):
            log.info("daily budget used up for %s trigger, staying silent", trigger)
            return []

        # Everything the prompt needs from the database, read in one Unit of Work that is
        # closed before the slow part (retrieval, LLM call).
        async with self.uow() as uow:
            window = await uow.messages.recent(chat_id, self.settings.context_messages)
            by_id = {m.message_id: m for m in window}
            for message_id in _missing_reply_targets([*window, msg], by_id):
                if (target := await uow.messages.get(chat_id, message_id)) is not None:
                    by_id[message_id] = target
            note_order, names = self._note_order(window, msg)
            notes = await uow.notes.for_users(note_order)
            stored_profile = await uow.state.profile()

        def lookup(message_id: int | None) -> ChatMessage | None:
            return by_id.get(message_id) if message_id is not None else None

        def line(m: ChatMessage) -> str:
            target = lookup(m.reply_to)
            return format_line(self._display(m), self._display(target).name if target else None)

        history = [line(m) for m in window if m.message_id != msg.message_id]
        examples = await self._examples(self._query(msg, window, lookup))
        messages = build_messages(
            profile=load_profile(stored_profile, self.settings.data_dir),
            facts=load_facts(self.settings.data_dir),
            notes=[(names[uid], notes[uid]) for uid in note_order if uid in notes][:MAX_NOTES],
            examples=examples,
            history=history,
            trigger_line=line(msg),
        )

        await self.budget.record(today)
        try:
            text = await self.llm.complete(messages)
        except LLMError as exc:
            log.warning("LLM call failed, staying silent: %s", exc)
            return []
        parts = split_reply(text)
        if not parts:
            log.info("LLM returned no usable text, staying silent")
        return parts

    def _display(self, m: ChatMessage) -> ChatMessage:
        if self.bot_user_id is not None and m.user_id == self.bot_user_id:
            return replace(m, name=PERSONA_LABEL, username=None)
        return m

    def _note_order(
        self,
        window: Sequence[ChatMessage],
        msg: ChatMessage,
    ) -> tuple[list[int], dict[int, str]]:
        """Whose notes to show: trigger sender first, then people in the window, most recent
        first. Returns the user ids in that order and their display names."""
        order: list[int] = []
        names: dict[int, str] = {}
        if msg.user_id is not None:
            order.append(msg.user_id)
        for m in reversed(window):
            if m.user_id is None or m.is_bot or m.user_id == self.bot_user_id:
                continue
            names.setdefault(m.user_id, m.name)
            if m.user_id not in order:
                order.append(m.user_id)
        if msg.user_id is not None:
            names.setdefault(msg.user_id, msg.name)
        return order, names

    @staticmethod
    def _query(
        msg: ChatMessage,
        window: Sequence[ChatMessage],
        lookup: Callable[[int | None], ChatMessage | None],
    ) -> str:
        """What the trigger answers (replied-to message, else the previous one) + the trigger."""
        prior = lookup(msg.reply_to)
        if prior is None:
            earlier = [m for m in window if m.message_id < msg.message_id]
            prior = earlier[-1] if earlier else None
        return "\n".join(t for t in (prior.text if prior else "", msg.text) if t)

    async def _examples(self, query: str) -> list[CorpusEntry]:
        try:  # embedding is CPU work: keep it off the event loop
            return await asyncio.to_thread(self.retriever.search, query, self.settings.examples_k)
        except Exception:
            log.exception("example retrieval failed, replying without examples")
            return []


def _missing_reply_targets(msgs: Iterable[ChatMessage], known: dict[int, ChatMessage]) -> set[int]:
    """Ids of replied-to messages that are not in `known` (older than the context window)."""
    return {m.reply_to for m in msgs if m.reply_to is not None and m.reply_to not in known}
