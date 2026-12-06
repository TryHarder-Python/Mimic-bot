from abc import ABC, abstractmethod
from collections.abc import Iterable

from mimicbot.dto import ChatMessage


class MessageRepository(ABC):
    """Chat messages we have seen (from the export or live), keyed by (chat_id, message_id)."""

    @abstractmethod
    async def add(self, chat_id: int, msg: ChatMessage) -> None:
        """Store a message; one with the same (chat_id, message_id) is replaced."""

    @abstractmethod
    async def add_many(self, chat_id: int, msgs: Iterable[ChatMessage]) -> None: ...

    @abstractmethod
    async def recent(self, chat_id: int, limit: int, up_to: int | None = None) -> list[ChatMessage]:
        """The last `limit` messages of the chat, oldest first; with `up_to`, the last ones
        with `message_id <= up_to`."""

    @abstractmethod
    async def get(self, chat_id: int, message_id: int) -> ChatMessage | None: ...

    @abstractmethod
    async def count(self, chat_id: int) -> int: ...
