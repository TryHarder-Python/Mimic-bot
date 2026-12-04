from abc import ABC, abstractmethod
from datetime import datetime


class UserRepository(ABC):
    """People who wrote in the chat, keyed by Telegram user id."""

    @abstractmethod
    async def upsert(self, user_id: int, name: str, username: str | None, seen_at: datetime) -> None:
        """Insert the user, or update name, username and last-seen time."""
