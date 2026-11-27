from datetime import date

from mimicbot.budget import RequestBudget
from mimicbot.triggers import Trigger


def test_budget_random_stops_at_70_percent(db):
    b = RequestBudget(db, daily_limit=10)
    d = date(2026, 11, 18)
    for _ in range(7):
        b.record(d)
    assert not b.allow(Trigger.RANDOM, d) and b.allow(Trigger.NAME, d)
    for _ in range(3):
        b.record(d)
    assert not b.allow(Trigger.NAME, d)
    assert b.allow(Trigger.RANDOM, date(2026, 11, 19))
    assert b.used(d) == 10 and b.used(date(2026, 11, 19)) == 0
