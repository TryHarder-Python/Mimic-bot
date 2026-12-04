from datetime import date

from mimicbot.services.budget import RequestBudget
from mimicbot.services.triggers import Trigger


def test_budget_random_stops_at_random_limit(db):
    b = RequestBudget(db, daily_limit=10, random_limit=7)
    d = date(2026, 11, 18)
    for _ in range(7):
        b.record(d)
    assert not b.allow(Trigger.RANDOM, d) and b.allow(Trigger.NAME, d)
    for _ in range(3):
        b.record(d)
    assert not b.allow(Trigger.NAME, d)
    assert b.allow(Trigger.RANDOM, date(2026, 11, 19))
    assert b.used(d) == 10 and b.used(date(2026, 11, 19)) == 0


def test_random_limit_above_daily_limit_is_capped(db):
    b = RequestBudget(db, daily_limit=5, random_limit=140)
    d = date(2026, 11, 18)
    for _ in range(4):
        b.record(d)
    assert b.allow(Trigger.RANDOM, d)
    b.record(d)
    assert not b.allow(Trigger.RANDOM, d) and not b.allow(Trigger.NAME, d)
