import io
import logging

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from mimicbot.db.engine import build_engine
from mimicbot.db.migrate import alembic_config, upgrade_to_head
from mimicbot.db.models import Base

TABLES = {"messages", "users", "people_notes", "persona_corpus", "settings", "alembic_version"}
NATURAL_KEYS = {
    "messages": ["chat_id", "message_id"],
    "users": ["user_id"],
    "people_notes": ["user_id"],
    "persona_corpus": ["source", "msg_id"],
    "settings": ["key"],
}


async def test_upgrade_creates_all_tables(engine):
    async with engine.connect() as conn:
        names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    assert names == TABLES


async def test_models_match_migrations(engine):
    async with engine.connect() as conn:
        diff = await conn.run_sync(lambda c: compare_metadata(MigrationContext.configure(c), Base.metadata))
    assert diff == []


async def test_every_table_has_id_and_unique_natural_key(engine):
    def check(c):
        insp = inspect(c)
        for table, key in NATURAL_KEYS.items():
            assert insp.get_pk_constraint(table)["constrained_columns"] == ["id"], table
            assert [u["column_names"] for u in insp.get_unique_constraints(table)] == [key], table

    async with engine.connect() as conn:
        await conn.run_sync(check)


async def test_upgrade_twice_is_a_noop(engine):
    await upgrade_to_head(engine)
    async with engine.connect() as conn:
        version = (await conn.exec_driver_sql("SELECT version_num FROM alembic_version")).scalar()
    assert version == ScriptDirectory.from_config(alembic_config()).get_current_head()


async def test_downgrade_drops_tables(engine):
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: command.downgrade(alembic_config(c), "base"))
        names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    assert names == {"alembic_version"}


def postgres_table_ddl() -> str:
    """The CREATE/ALTER TABLE statements of all migrations, base to head, as Postgres would get them
    (offline: no server needed). Data statements are left out: their bound values may carry casts
    like `::INTEGER`. A migration that reads the database (`op.get_bind()`, `sa.inspect`) can't run
    offline, here or with `alembic upgrade --sql`: skip that part when `op.get_context().as_sql`."""
    buffer = io.StringIO()
    context = MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": buffer})
    head_to_base = ScriptDirectory.from_config(alembic_config()).walk_revisions()
    with Operations.context(context):
        for script in reversed(list(head_to_base)):
            script.module.upgrade()
    statements = (s.strip() for s in buffer.getvalue().split(";"))
    return "\n".join(s for s in statements if s.startswith(("CREATE TABLE", "ALTER TABLE")))


def test_postgres_ids_are_64_bit():  # Review Focus 5: SQLite integers are always 64-bit, Postgres INTEGER is not
    sql = postgres_table_ddl()
    assert "INTEGER" not in sql and " SERIAL" not in sql  # Postgres' 32-bit types
    assert sql.count("id BIGSERIAL") == sql.count("CREATE TABLE")  # every table's own id
    for column in (
        "id BIGSERIAL",
        "chat_id BIGINT",
        "message_id BIGINT",
        "user_id BIGINT",
        "reply_to BIGINT",
        "msg_id BIGINT",
    ):
        assert column in sql, column


async def test_migrations_keep_app_loggers_enabled(tmp_path):  # Review Focus 4
    probe = logging.getLogger("mimicbot.test_probe")
    engine = build_engine(f"sqlite+aiosqlite:///{tmp_path / 'b.db'}")
    await upgrade_to_head(engine)
    await engine.dispose()
    assert not probe.disabled
