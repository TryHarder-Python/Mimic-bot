import itertools
import logging
from collections.abc import Awaitable, Callable

from mimicbot.dto import ChatMessage
from mimicbot.services.triggers import QueueSlot, Trigger

log = logging.getLogger(__name__)


Job = tuple[ChatMessage, Trigger, Callable[[ChatMessage, Trigger], Awaitable[None]]]


class ReplyCoordinator:
    """At most one reply in flight. While busy, each queue slot (direct triggers, context
    replies) keeps its latest job, replacing an older one; random triggers are dropped.
    When the running job ends, the pending job submitted first runs next, so a stream of
    direct triggers cannot starve a waiting context job."""

    def __init__(self) -> None:
        self._busy = False
        self._order = itertools.count()
        self._pending: dict[QueueSlot, tuple[int, Job]] = {}  # slot → (submission number, job)

    async def submit(
        self,
        msg: ChatMessage,
        trigger: Trigger,
        run: Callable[[ChatMessage, Trigger], Awaitable[None]],
    ) -> None:
        if self._busy:
            if (slot := trigger.queue_slot) is not None:
                if slot in self._pending:
                    log.info("pending %s job for message %s replaced", slot, self._pending[slot][1][0].message_id)
                self._pending[slot] = (next(self._order), (msg, trigger, run))
            return
        self._busy = True
        try:
            job: Job | None = (msg, trigger, run)
            while job is not None:
                job_msg, job_trigger, job_run = job
                try:
                    await job_run(job_msg, job_trigger)
                except Exception:
                    log.exception("reply job for message %s failed", job_msg.message_id)
                job = self._next()
        finally:
            self._busy = False

    def _next(self) -> Job | None:
        if not self._pending:
            return None
        oldest = min(self._pending, key=lambda slot: self._pending[slot][0])
        return self._pending.pop(oldest)[1]
