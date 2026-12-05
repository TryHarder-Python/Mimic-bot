from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mimicbot.db.repositories.sqlalchemy import (
    CorpusSqlAlchemyRepository,
    MessageSqlAlchemyRepository,
    NoteSqlAlchemyRepository,
    StateSqlAlchemyRepository,
    UserSqlAlchemyRepository,
)
from mimicbot.db.unit_of_work.interface import UnitOfWork


class SqlAlchemyUnitOfWork(UnitOfWork):
    """A Unit of Work on one `AsyncSession`. Build a factory with
    `partial(SqlAlchemyUnitOfWork, session_factory)`."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> Self:
        self._session = session = self._session_factory()
        self.messages = MessageSqlAlchemyRepository(session)
        self.users = UserSqlAlchemyRepository(session)
        self.notes = NoteSqlAlchemyRepository(session)
        self.corpus = CorpusSqlAlchemyRepository(session)
        self.state = StateSqlAlchemyRepository(session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            await self.rollback()  # no-op for what was committed
        finally:
            await self._session.close()
            self._session = None

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()
