from sqlalchemy.ext.asyncio import AsyncSession


class SqlAlchemyRepository:
    """What every SQLAlchemy repository shares: the Unit of Work's session. Repositories never
    commit; the Unit of Work does."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
