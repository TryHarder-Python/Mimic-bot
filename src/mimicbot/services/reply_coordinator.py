import logging
from collections.abc import Awaitable, Callable

from mimicbot.dto import ChatMessage
from mimicbot.services.triggers import QueueSlot, Trigger

log = logging.getLogger(__name__)


Job = tuple[ChatMessage, Trigger, Callable[[ChatMessage, Trigger], Awaitable[None]]]


class ReplyCoordinator:
    """At most one reply in flight. While busy, each queue slot (direct triggers, context
    replies) keeps its latest job, replacing an older one; random triggers are dropped.
    When the running job ends, the pending direct job runs first, then the context one."""

    def __init__(self) -> None:
        self._busy = False
        self._pending: dict[QueueSlot, Job] = {}

    async def submit(
        self,
        msg: ChatMessage,
        trigger: Trigger,
        run: Callable[[ChatMessage, Trigger], Awaitable[None]],
    ) -> None:
        if self._busy:
            if (slot := trigger.queue_slot) is not None:
                self._pending[slot] = (msg, trigger, run)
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
        for slot in (QueueSlot.DIRECT, QueueSlot.CONTEXT):
            if (job := self._pending.pop(slot, None)) is not None:
                return job
        return None
