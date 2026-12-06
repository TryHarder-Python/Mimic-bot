"""Test doubles shared by several test modules."""

import asyncio
import zlib
from collections.abc import Sequence

import numpy as np


class FakeEmbedder:
    """Deterministic bag-of-words vectors: same words (any order) → same vector."""

    dim = 64

    def __init__(self, *args, **kwargs) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        self.calls.append(list(texts))
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in text.lower().split():
                out[row, zlib.crc32(word.encode()) % self.dim] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1.0, norms)


class FakeLLM:
    """Returns `response` every time, or walks through `side_effects` (exceptions are raised)."""

    def __init__(self, response: str = "", side_effects: list | None = None, *args, **kwargs) -> None:
        self.response = response
        self.side_effects = list(side_effects) if side_effects is not None else None
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        result = self.side_effects.pop(0) if self.side_effects is not None else self.response
        if isinstance(result, BaseException):
            raise result
        return result


class FakeRetriever:
    def __init__(self, results=None) -> None:
        self.results = list(results or [])
        self.queries: list[tuple[str, int]] = []

    def search(self, query: str, k: int):
        self.queries.append((query, k))
        return self.results[:k]


class FakeBot:
    """Records Bot API calls; send_message returns a real aiogram Message from the bot."""

    def __init__(self, bot_id: int = 99, name: str = "MimicBot", member_status: str = "member") -> None:
        from aiogram.types import User

        self.id = bot_id
        self.user = User(id=bot_id, is_bot=True, first_name=name, username="mimic_test_bot")
        self.calls: list = []  # API methods awaited through shortcuts like message.reply()
        self.member_status = member_status  # what get_chat_member reports; "error" raises
        self.actions: list[dict] = []
        self.sent: list[dict] = []

    async def get_chat_member(self, chat_id, user_id):
        from types import SimpleNamespace

        from aiogram.exceptions import TelegramAPIError

        if self.member_status == "error":
            raise TelegramAPIError(method=None, message="Bad Request: chat not found")
        return SimpleNamespace(status=self.member_status)

    async def me(self):  # aiogram's Command filter calls this for "/cmd@botname"
        return self.user

    async def __call__(self, method, request_timeout=None):
        self.calls.append(method)
        return True

    async def send_chat_action(self, **kwargs):
        self.actions.append(kwargs)
        return True

    async def send_message(self, chat_id, text, **kwargs):
        from datetime import UTC, datetime

        from aiogram.types import Chat, Message

        self.sent.append({"chat_id": chat_id, "text": text, **kwargs})
        return Message(
            message_id=1000 + len(self.sent),
            date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="supergroup"),
            from_user=self.user,
            text=text,
        )


class FakeReplyService:
    """Stands in for ReplyService: answers every trigger with `parts`."""

    def __init__(self, parts: Sequence[str] = ("йо",)) -> None:
        self.parts = list(parts)
        self.calls: list[tuple] = []

    async def generate(self, chat_id, msg, trigger):
        self.calls.append((chat_id, msg.message_id, trigger))
        return self.parts


class FakeSender:
    """Stands in for TelegramSender: records what was sent, returns it as the bot's message."""

    def __init__(self, bot_id: int = 99) -> None:
        self.bot_id = bot_id
        self.sent: list[tuple[int, str, int | None]] = []

    async def send(self, chat_id: int, text: str, reply_to: int | None):
        from datetime import UTC, datetime

        from mimicbot.dto import ChatMessage

        self.sent.append((chat_id, text, reply_to))
        return ChatMessage(
            message_id=1000 + len(self.sent),
            user_id=self.bot_id,
            name="MimicBot",
            username="mimic_test_bot",
            text=text,
            reply_to=reply_to,
            date=datetime.now(UTC),
            is_bot=True,
        )


class FakeAddressCheck:
    """Stands in for AddressCheck: always gives `answer`, records (chat_id, message_id)."""

    def __init__(self, answer: bool = True) -> None:
        self.answer = answer
        self.calls: list[tuple[int, int]] = []

    async def is_addressed(self, chat_id, msg) -> bool:
        self.calls.append((chat_id, msg.message_id))
        return self.answer


class Gate:
    """Injected sleep for burst tests: every sleeper waits until `open()`."""

    def __init__(self) -> None:
        self.opened = asyncio.Event()
        self.seconds: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.seconds.append(seconds)
        await self.opened.wait()

    async def wait_for(self, n: int) -> None:
        """Wait (at most 2 s) until `n` callers have gone to sleep."""
        async with asyncio.timeout(2):
            while len(self.seconds) < n:
                await asyncio.sleep(0.005)

    def open(self) -> None:
        self.opened.set()
