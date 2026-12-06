from datetime import date

from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.services.triggers import Trigger


class RequestBudget:
    """Daily LLM request counter. Random replies stop after `random_limit` requests, so direct
    questions to the persona still get answers late in the day from the rest of `daily_limit`."""

    def __init__(self, uow: UnitOfWorkFactory, daily_limit: int, random_limit: int) -> None:
        self.uow = uow
        self.daily_limit = daily_limit
        self.random_limit = random_limit

    async def used(self, today: date) -> int:
        async with self.uow() as uow:
            return await uow.state.budget_used(today)

    async def allow(self, trigger: Trigger, today: date) -> bool:
        limit = self.daily_limit if trigger.is_direct else min(self.random_limit, self.daily_limit)
        return await self.used(today) < limit

    async def record(self, today: date) -> int:
        async with self.uow() as uow:
            used = await uow.state.increment_budget(today)
            await uow.commit()
        return used
