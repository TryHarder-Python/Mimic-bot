"""Alembic environment. Two ways in:

- `uv run alembic …` (dev commands): connects to `Settings().database_url` itself;
- `mimicbot.db.migrate.upgrade_to_head` (bot / prepare startup, tests): passes an open
  connection in `config.attributes["connection"]`, so it runs inside the app's event loop.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from mimicbot.config import Settings
from mimicbot.db.engine import build_engine
from mimicbot.db.models import Base

config = context.config

# Only for the CLI: programmatic runs have no ini file, and the app's loggers must stay enabled.
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations(connection: Connection) -> None:
    # batch mode: SQLite can't ALTER most things, Alembic recreates the table instead
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_with_own_engine() -> None:
    engine = build_engine(Settings().database_url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


def run_offline() -> None:
    context.configure(
        url=Settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_offline()
elif (connection := config.attributes.get("connection")) is not None:
    run_migrations(connection)
else:
    asyncio.run(run_with_own_engine())
