import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime

from mimicbot.budget import RequestBudget
from mimicbot.config import Settings
from mimicbot.content import format_line
from mimicbot.db import Database
from mimicbot.llm import LLMClient, LLMError
from mimicbot.models import ChatMessage, CorpusEntry
from mimicbot.persona import load_facts, load_profile
from mimicbot.prompt import build_messages, split_reply
from mimicbot.retriever import Retriever
from mimicbot.triggers import Trigger

log = logging.getLogger(__name__)

MAX_NOTES = 15
PERSONA_LABEL = "Ostap"  # how the bot's own past messages are shown to the model


class ReplyService:
    """Builds the prompt for one trigger message and turns the LLM answer into 0–3 messages.
    Returns [] whenever the bot should stay silent (budget, LLM error, empty output)."""

    def __init__(
        self,
        db: Database,
        retriever: Retriever,
        llm: LLMClient,
        budget: RequestBudget,
        settings: Settings,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
        bot_user_id: int | None = None,
    ) -> None:
        self.db = db
        self.retriever = retriever
        self.llm = llm
        self.budget = budget
        self.settings = settings
        self.today = today
        self.bot_user_id = bot_user_id

    async def generate(self, chat_id: int, msg: ChatMessage, trigger: Trigger) -> list[str]:
        today = self.today()
        if not self.budget.allow(trigger, today):
            log.info("daily budget used up for %s trigger, staying silent", trigger)
            return []

        window = self.db.recent_messages(chat_id, self.settings.context_messages)
        by_id = {m.message_id: m for m in window}

        def lookup(message_id: int | None) -> ChatMessage | None:
            if message_id is None:
                return None
            return by_id.get(message_id) or self.db.get_message(chat_id, message_id)

        def line(m: ChatMessage) -> str:
            target = lookup(m.reply_to)
            return format_line(self._display(m), self._display(target).name if target else None)

        history = [line(m) for m in window if m.message_id != msg.message_id]
        examples = await self._examples(self._query(msg, window, lookup))
        messages = build_messages(
            profile=load_profile(self.db, self.settings.data_dir),
            facts=load_facts(self.settings.data_dir),
            notes=self._notes(window, msg),
            examples=examples,
            history=history,
            trigger_line=line(msg),
        )

        self.budget.record(today)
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

    def _notes(self, window: Sequence[ChatMessage], msg: ChatMessage) -> list[tuple[str, str]]:
        """Notes for people in the window: trigger sender first, then most recent first."""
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
        notes = self.db.notes_for(order)
        return [(names[uid], notes[uid]) for uid in order if uid in notes][:MAX_NOTES]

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


Job = tuple[ChatMessage, Trigger, Callable[[ChatMessage, Trigger], Awaitable[None]]]


class ReplyCoordinator:
    """At most one reply in flight. While busy, the latest direct trigger waits as the
    single pending job (replacing an older pending one); random triggers are dropped."""

    def __init__(self) -> None:
        self._busy = False
        self._pending: Job | None = None

    async def submit(
        self,
        msg: ChatMessage,
        trigger: Trigger,
        run: Callable[[ChatMessage, Trigger], Awaitable[None]],
    ) -> None:
        if self._busy:
            if trigger.is_direct:
                self._pending = (msg, trigger, run)
            return
        self._busy = True
        try:
            job: Job | None = (msg, trigger, run)
            while job is not None:
                job_msg, job_trigger, job_run = job
                try:
                    await job_run(job_msg, job_trigger)
                except Exception:
                    log.exception("reply job for message %s failed", job_msg.message_id)
                job, self._pending = self._pending, None
        finally:
            self._busy = False
