"""Logic that two or more repositories share. The only module with dialect-specific code."""

from collections.abc import Mapping, Sequence

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from mimicbot.db.models import Base


class GetByMixin[ModelT: Base]:
    """Find one row by its natural key. (`session.get` only looks rows up by `id`.)"""

    model: type[ModelT]
    session: AsyncSession

    async def _get_by(self, **values: object) -> ModelT | None:
        # populate_existing: a value upserted earlier in this session is read back fresh,
        # not from the session's cached copy of the row
        stmt = select(self.model).filter_by(**values).execution_options(populate_existing=True)
        return await self.session.scalar(stmt)


class UpsertMixin:
    """INSERT … ON CONFLICT on the model's natural key, for SQLite and Postgres."""

    model: type[Base]
    session: AsyncSession

    def _insert(self) -> sqlite.Insert | postgresql.Insert:
        """A Core INSERT for the model's table in the session's dialect (both dialects have
        the same `on_conflict_do_update` / `on_conflict_do_nothing` API)."""
        table = self.model.__table__
        dialect = self.session.get_bind().dialect.name
        if dialect == "sqlite":
            return sqlite.insert(table)
        if dialect == "postgresql":
            return postgresql.insert(table)
        raise NotImplementedError(f"upserts are not implemented for {dialect}")

    async def _upsert(self, rows: Sequence[Mapping[str, object]], update_columns: Sequence[str]) -> None:
        """Insert `rows`; on a natural-key conflict update `update_columns` in place (the row
        keeps its `id`). Runs as executemany, so big batches don't hit SQLite's parameter limit."""
        if not rows:
            return
        stmt = self._insert()
        stmt = stmt.on_conflict_do_update(
            index_elements=list(self.model.natural_key),
            set_={column: stmt.excluded[column] for column in update_columns},
        )
        await self.session.execute(stmt, list(rows))
