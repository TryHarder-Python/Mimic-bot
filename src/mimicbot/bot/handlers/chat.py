"""Every other message in an allowed chat: translated to a ChatMessage and handed to
ChatService, which stores it and decides whether the bot answers."""

from aiogram import Router
from aiogram.enums import ChatType
from aiogram.types import Message

from mimicbot.dto import ChatMessage
from mimicbot.services.chat_service import ChatService

router = Router(name="chat")


@router.message()
async def on_message(message: Message, chat_service: ChatService) -> None:
    replied = message.reply_to_message
    await chat_service.handle_message(
        message.chat.id,
        ChatMessage.from_aiogram(message),
        reply_to_user_id=replied.from_user.id if replied and replied.from_user else None,
        private=message.chat.type == ChatType.PRIVATE,
    )
