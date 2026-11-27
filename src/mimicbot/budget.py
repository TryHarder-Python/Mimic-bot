import math
from datetime import date

from mimicbot.db import Database
from mimicbot.triggers import Trigger


class RequestBudget:
    """Daily LLM request counter. Random replies may only use the first `random_share`
    of the budget, so direct questions to Ostap still get answers late in the day."""

    def __init__(self, db: Database, daily_limit: int, random_share: float = 0.7) -> None:
        self.db = db
        self.daily_limit = daily_limit
        self.random_share = random_share

    @staticmethod
    def _key(today: date) -> str:
        return f"budget:{today.isoformat()}"

    def used(self, today: date) -> int:
        return int(self.db.get_setting(self._key(today), "0"))

    def allow(self, trigger: Trigger, today: date) -> bool:
        limit = self.daily_limit if trigger.is_direct else math.floor(self.daily_limit * self.random_share)
        return self.used(today) < limit

    def record(self, today: date) -> int:
        return self.db.increment_counter(self._key(today))
