"""aiogram handlers. Dependencies (db, settings, policy, service, coordinator, budget, me)
come from the Dispatcher's workflow data, see `bot/app.py`."""

import logging
from dataclasses import replace
from datetime import UTC, datetime

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, User

from mimicbot.bot.commands import parse_chance, status_text
from mimicbot.bot.convert import from_aiogram
from mimicbot.bot.delivery import deliver
from mimicbot.budget import RequestBudget
from mimicbot.config import Settings
from mimicbot.db import Database
from mimicbot.models import ChatMessage
from mimicbot.reply_service import ReplyCoordinator, ReplyService
from mimicbot.triggers import Trigger, TriggerInput, TriggerPolicy

log = logging.getLogger(__name__)
router = Router(name="mimicbot")

_ADMIN_STATUSES = {"administrator", "creator"}
_ignored_chats: set[int] = set()


def _allowed_chat(message: Message, settings: Settings) -> bool:
    chat = message.chat
    if chat.id == settings.group_chat_id:
        return True
    return chat.type == ChatType.PRIVATE and chat.id == settings.owner_user_id


async def _is_admin(message: Message, bot: Bot, settings: Settings) -> bool:
    if message.sender_chat is not None and message.sender_chat.id == message.chat.id:
        return True  # anonymous admin of this group
    user = message.from_user
    if user is None:
        return False
    if user.id == settings.owner_user_id:
        return True
    if message.chat.type == ChatType.PRIVATE:
        return False
    try:
        member = await bot.get_chat_member(message.chat.id, user.id)
    except TelegramAPIError:
        log.exception("could not check admin status of %s", user.id)
        return False
    return member.status in _ADMIN_STATUSES


async def _may_command(message: Message, bot: Bot, settings: Settings) -> bool:
    return _allowed_chat(message, settings) and await _is_admin(message, bot, settings)


def current_chance(db: Database, settings: Settings) -> float:
    """`/mimic_chance` override from the DB, else RANDOM_REPLY_CHANCE."""
    raw = db.get_setting("random_chance")
    try:
        return float(raw) if raw is not None else settings.random_reply_chance
    except ValueError:
        return settings.random_reply_chance


def _last_bot_reply_at(db: Database) -> datetime | None:
    raw = db.get_setting("last_bot_reply_at")
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


# --- admin commands -----------------------------------------------------------------


@router.message(Command("mimic_on"))
async def cmd_on(message: Message, bot: Bot, db: Database, settings: Settings) -> None:
    if await _may_command(message, bot, settings):
        db.set_setting("enabled", "1")
        await message.reply("Остап знову на зв'язку ✅")


@router.message(Command("mimic_off"))
async def cmd_off(message: Message, bot: Bot, db: Database, settings: Settings) -> None:
    if await _may_command(message, bot, settings):
        db.set_setting("enabled", "0")
        await message.reply("Остап мовчить ⛔")


@router.message(Command("mimic_status"))
async def cmd_status(
    message: Message, bot: Bot, db: Database, settings: Settings, budget: RequestBudget
) -> None:
    if not await _may_command(message, bot, settings):
        return
    text = status_text(
        enabled=db.get_setting("enabled") != "0",
        model=settings.llm_model,
        chance=current_chance(db, settings),
        used=budget.used(datetime.now(UTC).date()),
        limit=settings.daily_request_budget,
        stored=db.count_messages(settings.group_chat_id),
    )
    await message.reply(text)


@router.message(Command("persona_chance"))
async def cmd_chance(
    message: Message, bot: Bot, db: Database, settings: Settings, command: CommandObject
) -> None:
    if not await _may_command(message, bot, settings):
        return
    chance = parse_chance(command.args)
    if chance is None:
        await message.reply("Використання: /mimic_chance 0-100 (відсоток випадкових відповідей)")
        return
    db.set_setting("random_chance", str(chance))
    await message.reply(f"Випадкові відповіді: {chance * 100:g}%")


# --- every other message ------------------------------------------------------------


def _trigger_input(message: Message, msg: ChatMessage, me: User) -> TriggerInput:
    replied = message.reply_to_message
    reply_user = replied.from_user if replied is not None else None
    mention = f"@{me.username}".lower() if me.username else None
    return TriggerInput(
        text=msg.text,
        reply_to_user_id=reply_user.id if reply_user is not None else None,
        mentions_bot=mention is not None and mention in msg.text.lower(),
        from_bot=msg.is_bot,
    )


@router.message()
async def on_message(
    message: Message,
    bot: Bot,
    db: Database,
    settings: Settings,
    policy: TriggerPolicy,
    service: ReplyService,
    coordinator: ReplyCoordinator,
    me: User,
) -> None:
    if not _allowed_chat(message, settings):
        if message.chat.id not in _ignored_chats:
            _ignored_chats.add(message.chat.id)
            log.info("ignoring chat %s (%s): not GROUP_CHAT_ID / owner's private chat",
                     message.chat.id, message.chat.title or message.chat.type)
        return

    msg = from_aiogram(message)
    if not msg.text:  # joins, pins and other service events
        return
    chat_id = message.chat.id
    db.add_message(chat_id, msg)
    if msg.user_id is not None:
        db.upsert_user(msg.user_id, msg.name, msg.username, msg.date)

    if db.get_setting("enabled") == "0":
        return
    if message.chat.type == ChatType.PRIVATE:
        trigger: Trigger | None = Trigger.MENTION  # owner testing: always answer
    else:
        active = replace(policy, random_chance=current_chance(db, settings))
        trigger = active.detect(_trigger_input(message, msg, me), datetime.now(UTC), _last_bot_reply_at(db))
    if trigger is None:
        return
    log.info("trigger %s on message %s from %s", trigger, msg.message_id, msg.name)

    async def run(m: ChatMessage, t: Trigger) -> None:
        parts = await service.generate(chat_id, m, t)
        if parts:
            await deliver(bot, db, chat_id, m.message_id, parts)

    await coordinator.submit(msg, trigger, run)
