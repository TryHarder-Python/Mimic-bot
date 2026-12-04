from mimicbot.db.engine import build_engine


async def test_sqlite_pragmas_on_every_connection(tmp_path):
    engine = build_engine(f"sqlite+aiosqlite:///{tmp_path / 'a.db'}")
    async with engine.connect() as conn:
        assert (await conn.exec_driver_sql("PRAGMA journal_mode")).scalar() == "wal"
        assert (await conn.exec_driver_sql("PRAGMA busy_timeout")).scalar() == 5000
    await engine.dispose()


async def test_engine_creates_missing_parent_dir(tmp_path):
    path = tmp_path / "nested" / "dir" / "a.db"
    engine = build_engine(f"sqlite+aiosqlite:///{path}")
    async with engine.connect():
        pass
    await engine.dispose()
    assert path.exists()
