from datetime import date

from mimicbot.services.budget import RequestBudget
from mimicbot.services.triggers import Trigger


async def test_budget_random_stops_at_random_limit(uow):
    b = RequestBudget(uow, daily_limit=10, random_limit=7)
    d = date(2026, 11, 18)
    for _ in range(7):
        await b.record(d)
    assert not await b.allow(Trigger.RANDOM, d) and await b.allow(Trigger.NAME, d)
    for _ in range(3):
        await b.record(d)
    assert not await b.allow(Trigger.NAME, d)
    assert await b.allow(Trigger.RANDOM, date(2026, 11, 19))
    assert await b.used(d) == 10 and await b.used(date(2026, 11, 19)) == 0


async def test_random_limit_above_daily_limit_is_capped(uow):
    b = RequestBudget(uow, daily_limit=5, random_limit=140)
    d = date(2026, 11, 18)
    for _ in range(4):
        await b.record(d)
    assert await b.allow(Trigger.RANDOM, d)
    await b.record(d)
    assert not await b.allow(Trigger.RANDOM, d) and not await b.allow(Trigger.NAME, d)


async def test_context_uses_the_random_cutoff(uow):
    b = RequestBudget(uow, daily_limit=10, random_limit=7)
    d = date(2026, 11, 18)
    for _ in range(7):
        await b.record(d)
    assert not await b.allow(Trigger.CONTEXT, d) and await b.allow(Trigger.NAME, d)
