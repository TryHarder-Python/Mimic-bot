from abc import ABC, abstractmethod
from collections.abc import Callable
from types import TracebackType
from typing import Self

from mimicbot.db.repositories import (
    CorpusRepository,
    MessageRepository,
    NoteRepository,
    StateRepository,
    UserRepository,
)


class UnitOfWork(ABC):
    """One short database transaction with all repositories on it:

        async with uow() as u:
            await u.messages.add(chat_id, msg)
            await u.commit()  # leaving without commit (or on an exception) rolls back

    Never await an LLM call, a Telegram send or embedding work inside a Unit of Work that has
    written: SQLite allows one writer at a time, everyone else would wait for the lock."""

    messages: MessageRepository
    users: UserRepository
    notes: NoteRepository
    corpus: CorpusRepository
    state: StateRepository

    @abstractmethod
    async def __aenter__(self) -> Self: ...

    @abstractmethod
    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Roll back whatever was not committed. Never swallows the exception."""

    @abstractmethod
    async def commit(self) -> None: ...

    @abstractmethod
    async def rollback(self) -> None: ...


# What services receive: call it to start a new Unit of Work.
type UnitOfWorkFactory = Callable[[], UnitOfWork]
