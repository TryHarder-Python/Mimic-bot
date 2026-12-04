from collections.abc import Iterable, Sequence

import numpy as np
from sqlalchemy import bindparam, func, select, update

from mimicbot.db.models import CorpusEntryModel
from mimicbot.db.repositories.interfaces import CorpusRepository
from mimicbot.db.repositories.sqlalchemy.base import SqlAlchemyRepository
from mimicbot.db.repositories.sqlalchemy.mixins import UpsertMixin
from mimicbot.dto import CorpusEntry


class SqlAlchemyCorpusRepository(UpsertMixin, SqlAlchemyRepository, CorpusRepository):
    model = CorpusEntryModel

    async def add_entries(self, entries: Iterable[CorpusEntry]) -> int:
        rows = [
            {"source": e.source, "msg_id": e.msg_id, "context": e.context, "reply": e.reply}
            for e in entries
        ]
        if not rows:
            return 0
        # rowcount of an executemany isn't reliable across drivers: count before and after
        before = await self._count()
        stmt = self._insert().on_conflict_do_nothing(index_elements=list(CorpusEntryModel.natural_key))
        await self.session.execute(stmt, rows)
        return await self._count() - before

    async def without_vectors(self) -> list[CorpusEntry]:
        stmt = (
            select(CorpusEntryModel)
            .where(CorpusEntryModel.vector.is_(None))
            .order_by(CorpusEntryModel.source, CorpusEntryModel.msg_id)
        )
        return [row.to_dto() for row in await self.session.scalars(stmt)]

    async def set_vectors(self, keys: Sequence[tuple[str, int]], vectors: np.ndarray) -> None:
        vectors = np.asarray(vectors, dtype=np.float32)
        rows = [
            {"b_source": source, "b_msg_id": msg_id, "b_vector": vector.tobytes()}
            for (source, msg_id), vector in zip(keys, vectors, strict=True)
        ]
        if not rows:
            return
        table = CorpusEntryModel.__table__
        stmt = (
            update(table)
            .where(table.c.source == bindparam("b_source"), table.c.msg_id == bindparam("b_msg_id"))
            .values(vector=bindparam("b_vector"))
        )
        await self.session.execute(stmt, rows)

    async def with_vectors(self) -> tuple[list[CorpusEntry], np.ndarray]:
        stmt = (
            select(CorpusEntryModel)
            .where(CorpusEntryModel.vector.is_not(None))
            .order_by(CorpusEntryModel.source, CorpusEntryModel.msg_id)
        )
        rows = (await self.session.scalars(stmt)).all()
        if not rows:
            return [], np.zeros((0, 0), dtype=np.float32)
        matrix = np.stack([np.frombuffer(row.vector, dtype=np.float32) for row in rows])
        return [row.to_dto() for row in rows], matrix

    async def _count(self) -> int:
        return await self.session.scalar(select(func.count()).select_from(CorpusEntryModel))
