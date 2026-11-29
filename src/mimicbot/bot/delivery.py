import asyncio
from collections.abc import Awaitable, Callable

from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.types import ReplyParameters

from mimicbot.models import ChatMessage


def typing_delay(text: str) -> float:
    """Seconds of "typing…" before a message: 1 s plus 1 s per 30 chars, at most 6 s."""
    return min(6.0, max(1.0, 1.0 + len(text) / 30))


class TelegramSender:
    """`chat_service.Sender` over the Bot API: shows "typing…" for a while, then sends."""

    def __init__(self, bot: Bot, sleep: Callable[[float], Awaitable[object]] = asyncio.sleep) -> None:
        self.bot = bot
        self.sleep = sleep

    async def send(self, chat_id: int, text: str, reply_to: int | None) -> ChatMessage:
        await self.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        await self.sleep(typing_delay(text))
        extra = {}
        if reply_to is not None:
            # the trigger may be deleted while we "type": then send without the reply
            extra["reply_parameters"] = ReplyParameters(message_id=reply_to, allow_sending_without_reply=True)

        sent = await self.bot.send_message(chat_id=chat_id, text=text, **extra)
        return ChatMessage.from_aiogram(sent)
