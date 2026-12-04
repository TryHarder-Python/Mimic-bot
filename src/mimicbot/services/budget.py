from datetime import date

from mimicbot.db.database import Database
from mimicbot.services.triggers import Trigger


class RequestBudget:
    """Daily LLM request counter. Random replies stop after `random_limit` requests, so direct
    questions to Ostap still get answers late in the day from the rest of `daily_limit`."""

    def __init__(self, db: Database, daily_limit: int, random_limit: int) -> None:
        self.db = db
        self.daily_limit = daily_limit
        self.random_limit = random_limit

    @staticmethod
    def _key(today: date) -> str:
        return f"budget:{today.isoformat()}"

    def used(self, today: date) -> int:
        return int(self.db.get_setting(self._key(today), "0"))

    def allow(self, trigger: Trigger, today: date) -> bool:
        limit = self.daily_limit if trigger.is_direct else min(self.random_limit, self.daily_limit)
        return self.used(today) < limit

    def record(self, today: date) -> int:
        return self.db.increment_counter(self._key(today))
