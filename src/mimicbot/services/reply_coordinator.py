import logging
from collections.abc import Awaitable, Callable

from mimicbot.dto import ChatMessage
from mimicbot.services.triggers import Trigger

log = logging.getLogger(__name__)


Job = tuple[ChatMessage, Trigger, Callable[[ChatMessage, Trigger], Awaitable[None]]]


class ReplyCoordinator:
    """At most one reply in flight. While busy, the latest direct trigger waits as the
    single pending job (replacing an older pending one); random triggers are dropped."""

    def __init__(self) -> None:
        self._busy = False
        self._pending: Job | None = None

    async def submit(
        self,
        msg: ChatMessage,
        trigger: Trigger,
        run: Callable[[ChatMessage, Trigger], Awaitable[None]],
    ) -> None:
        if self._busy:
            if trigger.is_direct:
                self._pending = (msg, trigger, run)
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
                job, self._pending = self._pending, None
        finally:
            self._busy = False
