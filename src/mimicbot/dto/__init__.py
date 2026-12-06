"""Plain data passed between layers. No database or Telegram objects leave their adapters."""

from mimicbot.dto.bot_status import BotStatus
from mimicbot.dto.chat_message import ChatMessage
from mimicbot.dto.corpus_entry import CorpusEntry
from mimicbot.dto.media import Media
from mimicbot.dto.persona import Persona

__all__ = ["BotStatus", "ChatMessage", "CorpusEntry", "Media", "Persona"]
