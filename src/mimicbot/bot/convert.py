from datetime import UTC

from aiogram.types import Message

from mimicbot.content import media_placeholder
from mimicbot.models import ChatMessage


def _placeholder(message: Message) -> str:
    # animation must be checked before document: Telegram sets both for GIFs
    if message.sticker:
        return media_placeholder("sticker", emoji=message.sticker.emoji)
    if message.photo:
        return media_placeholder("photo")
    if message.voice:
        return media_placeholder("voice_message")
    if message.video_note:
        return media_placeholder("video_message")
    if message.animation:
        return media_placeholder("animation")
    if message.video:
        return media_placeholder("video_file")
    if message.audio:
        return media_placeholder("audio_file")
    if message.document:
        return media_placeholder("document")
    if message.poll:
        return media_placeholder("poll", extra=message.poll.question)
    return ""


def from_aiogram(message: Message) -> ChatMessage:
    """Live Telegram message → ChatMessage. Messages sent on behalf of a chat (anonymous
    admins, linked channel posts) carry `sender_chat`; their `from_user`, if any, is a
    placeholder account, so the chat is used as the sender."""
    if message.sender_chat is not None:
        chat = message.sender_chat
        user_id, name, username, is_bot = None, chat.title or chat.full_name or "?", chat.username, False
    elif message.from_user is not None:
        user = message.from_user
        user_id, name, username, is_bot = user.id, user.full_name, user.username, user.is_bot
    else:
        user_id, name, username, is_bot = None, "?", None, False

    body = message.text or message.caption or ""
    date = message.date if message.date.tzinfo else message.date.replace(tzinfo=UTC)
    return ChatMessage(
        message_id=message.message_id,
        user_id=user_id,
        name=name,
        username=username,
        text=f"{_placeholder(message)} {body}".strip(),
        reply_to=message.reply_to_message.message_id if message.reply_to_message else None,
        date=date.astimezone(UTC),
        is_bot=is_bot,
    )
