import asyncio
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime

from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.types import ReplyParameters

from mimicbot.db import Database
from mimicbot.models import ChatMessage


def typing_delay(text: str) -> float:
    """Seconds of "typing…" before a message: 1 s plus 1 s per 30 chars, at most 6 s."""
    return min(6.0, max(1.0, 1.0 + len(text) / 30))


async def deliver(
    bot: Bot,
    db: Database,
    chat_id: int,
    reply_to_message_id: int,
    parts: Sequence[str],
    sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> None:
    """Send the parts as separate messages, the first one as a reply to the trigger."""
    sent_any = False
    try:
        for index, part in enumerate(parts):
            await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
            await sleep(typing_delay(part))
            extra = {}
            if index == 0:
                extra["reply_parameters"] = ReplyParameters(
                    message_id=reply_to_message_id, allow_sending_without_reply=True
                )
            sent = await bot.send_message(chat_id=chat_id, text=part, **extra)
            db.add_message(chat_id, ChatMessage.from_aiogram(sent))
            sent_any = True
    finally:
        if sent_any:  # starts the cooldown for random replies
            db.set_setting("last_bot_reply_at", datetime.now(UTC).isoformat())
