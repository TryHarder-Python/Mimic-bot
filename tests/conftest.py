import pytest

from mimicbot.db.database import Database
from mimicbot.db.engine import build_engine, build_session_factory
from mimicbot.db.migrate import upgrade_to_head


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "t.db")
    yield database
    database.close()


@pytest.fixture
async def engine(tmp_path):
    """A migrated SQLite database in a temp file. A short busy timeout makes a write
    transaction left open by mistake fail fast instead of waiting 5 s."""
    engine = build_engine(f"sqlite+aiosqlite:///{tmp_path / 'uow.db'}", busy_timeout_ms=200)
    await upgrade_to_head(engine)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(engine):
    return build_session_factory(engine)


@pytest.fixture
async def session(session_factory):
    async with session_factory() as session:
        yield session
