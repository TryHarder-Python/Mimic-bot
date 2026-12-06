import asyncio
import logging
from datetime import timedelta
from functools import partial

from aiogram import Bot, Dispatcher

from mimicbot.bot.delivery import TelegramSender
from mimicbot.bot.handlers import router
from mimicbot.config import Settings
from mimicbot.db.engine import build_engine, build_session_factory
from mimicbot.db.migrate import upgrade_to_head
from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.db.unit_of_work.sqlalchemy import SqlAlchemyUnitOfWork
from mimicbot.llm.client import LLMClient
from mimicbot.llm.embeddings import FastEmbedder
from mimicbot.services.address_check import AddressCheck
from mimicbot.services.budget import RequestBudget
from mimicbot.services.chat_service import ChatService
from mimicbot.services.reply_service import ReplyService
from mimicbot.services.retriever import Retriever
from mimicbot.services.triggers import TriggerPolicy, build_name_pattern

log = logging.getLogger(__name__)


async def run() -> None:
    settings = Settings()
    settings.require_bot()

    engine = build_engine(settings.database_url)
    try:
        await upgrade_to_head(engine)  # creates the database on the first run
        uow = partial(SqlAlchemyUnitOfWork, build_session_factory(engine))
        await _run_bot(settings, uow)
    finally:
        await engine.dispose()


async def _run_bot(settings: Settings, uow: UnitOfWorkFactory) -> None:
    log.info("loading embedding model %s …", settings.embedding_model)
    embedder = await asyncio.to_thread(FastEmbedder, settings.embedding_model, settings.data_dir / "models")
    retriever = Retriever(uow, embedder)
    corpus_size = await retriever.reload()
    llm = LLMClient(
        settings.llm_base_url,
        settings.llm_api_key.get_secret_value(),
        settings.llm_model,
        max_tokens=settings.llm_max_tokens,
        temperature=settings.llm_temperature,
        reasoning_effort=settings.llm_reasoning_effort,
    )
    budget = RequestBudget(uow, settings.daily_request_budget, settings.random_reply_budget)

    # No default parse_mode: model output is plain text and may contain "<" or "*".
    bot = Bot(token=settings.bot_token.get_secret_value())
    try:
        me = await bot.me()  # cached: Command filters reuse it for /cmd@botname
        persona = settings.persona()
        policy = TriggerPolicy(
            bot_user_id=me.id,
            bot_username=me.username,
            namesake_ids=frozenset(settings.namesake_user_ids),
            name_pattern=build_name_pattern(persona.names, words=[persona.name]),
            random_chance=settings.random_reply_chance,
            cooldown=timedelta(minutes=settings.cooldown_minutes),
            context_window=timedelta(minutes=settings.context_window_minutes) if settings.context_replies else None,
        )
        replies = ReplyService(uow, retriever, llm, budget, settings, bot_user_id=me.id)
        address_check = (
            AddressCheck(uow, llm, budget, bot_user_id=me.id, persona_name=persona.name)
            if settings.context_replies
            else None
        )
        chat_service = ChatService(
            uow,
            settings,
            policy,
            replies,
            budget,
            TelegramSender(bot),
            address_check=address_check,
        )
        dp = Dispatcher(settings=settings, chat_service=chat_service)  # workflow data, see handlers
        dp.include_router(router)
        async with uow() as u:
            stored = await u.messages.count(settings.group_chat_id)
        log.info(
            "@%s started: group %s, owner %s, model %s, %d corpus examples, %d stored messages, context replies %s",
            me.username,
            settings.group_chat_id,
            settings.owner_user_id,
            settings.llm_model,
            corpus_size,
            stored,
            "on" if settings.context_replies else "off",
        )
        await dp.start_polling(bot, allowed_updates=["message"])
    finally:
        await bot.session.close()
