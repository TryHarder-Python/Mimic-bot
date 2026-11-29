from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Self

from aiogram.enums import ContentType

if TYPE_CHECKING:
    from aiogram.types import Message


class Media(StrEnum):
    """Non-text content of a message. The value is what the model sees instead of the file."""

    STICKER = "стікер"
    PHOTO = "фото"
    VOICE = "голосове"
    VIDEO_NOTE = "кружечок"
    ANIMATION = "гіфка"
    VIDEO = "відео"
    AUDIO = "аудіо"
    DOCUMENT = "файл"
    POLL = "опитування"
    OTHER = "медіа"

    def placeholder(self, detail: str | None = None) -> str:
        """`[фото]`, `[стікер 😂]`, `[опитування: куди?]`."""
        if not detail:
            return f"[{self}]"

        separator = ": " if self is Media.POLL else " "
        return f"[{self}{separator}{detail}]"


# Bot API content types we show to the model. Anything else (contacts, dice, service
# events…) gets no placeholder; a message left without text is not stored.
_AIOGRAM_MEDIA = {
    ContentType.STICKER: Media.STICKER,
    ContentType.PHOTO: Media.PHOTO,
    ContentType.LIVE_PHOTO: Media.PHOTO,  # also has `photo`, but content_type says LIVE_PHOTO
    ContentType.VOICE: Media.VOICE,
    ContentType.VIDEO_NOTE: Media.VIDEO_NOTE,
    ContentType.ANIMATION: Media.ANIMATION,  # aiogram checks animation before document
    ContentType.VIDEO: Media.VIDEO,
    ContentType.AUDIO: Media.AUDIO,
    ContentType.DOCUMENT: Media.DOCUMENT,
    ContentType.POLL: Media.POLL,
}


def _aiogram_placeholder(message: "Message") -> str:
    media = _AIOGRAM_MEDIA.get(message.content_type)
    if media is None:
        return ""

    detail = None
    if media is Media.STICKER:
        detail = message.sticker.emoji
    elif media is Media.POLL:
        detail = message.poll.question

    return media.placeholder(detail)


@dataclass(frozen=True)
class ChatMessage:
    """One group message, from the export or from live Telegram. `date` is UTC-aware."""

    message_id: int
    user_id: int | None  # None for channel / anonymous senders
    name: str
    username: str | None
    text: str  # media already turned into placeholders like "[фото]"
    reply_to: int | None
    date: datetime
    is_bot: bool = False

    @classmethod
    def from_aiogram(cls, message: "Message") -> Self:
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
        return cls(
            message_id=message.message_id,
            user_id=user_id,
            name=name,
            username=username,
            text=f"{_aiogram_placeholder(message)} {body}".strip(),
            reply_to=message.reply_to_message.message_id if message.reply_to_message else None,
            date=date.astimezone(UTC),
            is_bot=is_bot,
        )


@dataclass(frozen=True)
class CorpusEntry:
    """One example of how Ostap answered: what he saw (`context`) and what he wrote (`reply`)."""

    source: str  # "export" or the stem of an extra export file
    msg_id: int
    context: str
    reply: str
