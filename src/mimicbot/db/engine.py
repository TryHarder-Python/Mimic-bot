"""The async SQLAlchemy engine and session factory. The only place that knows the database is
SQLite: on SQLite every new connection gets WAL mode (the bot in Docker and `mimicbot-prepare`
on the host share one file) and a busy timeout instead of failing at once on a lock."""

from pathlib import Path

from sqlalchemy import event, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


def build_engine(url: str, *, busy_timeout_ms: int = 5000) -> AsyncEngine:
    engine = create_async_engine(url)
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return engine

    if parsed.database and parsed.database != ":memory:":
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)

    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
        cursor.close()

    return engine


def build_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Objects stay readable after commit; repositories turn them into DTOs anyway."""
    return async_sessionmaker(engine, expire_on_commit=False)
