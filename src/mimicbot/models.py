from dataclasses import dataclass
from datetime import datetime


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


@dataclass(frozen=True)
class CorpusEntry:
    """One example of how Ostap answered: what he saw (`context`) and what he wrote (`reply`)."""

    source: str  # "export" or the stem of an extra export file
    msg_id: int
    context: str
    reply: str
