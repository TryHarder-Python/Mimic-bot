import asyncio
from datetime import UTC, datetime

from mimicbot.dto import ChatMessage
from mimicbot.services.reply_coordinator import ReplyCoordinator
from mimicbot.services.triggers import Trigger


def cmsg(mid):
    return ChatMessage(mid, 1, "Ярема", None, "hi", None, datetime(2026, 11, 18, 12, 0, tzinfo=UTC))


async def test_coordinator_coalesces():
    started = asyncio.Event()
    release = asyncio.Event()
    ran = []

    async def run(m, t):
        ran.append(m.message_id)
        started.set()
        await release.wait()

    c = ReplyCoordinator()
    first = asyncio.create_task(c.submit(cmsg(1), Trigger.NAME, run))
    await started.wait()
    await c.submit(cmsg(2), Trigger.RANDOM, run)  # dropped
    await c.submit(cmsg(3), Trigger.NAME, run)  # pending
    await c.submit(cmsg(4), Trigger.MENTION, run)  # replaces m3
    release.set()
    await first
    assert ran == [1, 4]


async def test_coordinator_survives_failing_job():
    ran = []

    async def boom(m, t):
        raise RuntimeError("x")

    async def ok(m, t):
        ran.append(m.message_id)

    c = ReplyCoordinator()
    await c.submit(cmsg(1), Trigger.NAME, boom)
    await c.submit(cmsg(2), Trigger.NAME, ok)
    assert ran == [2]


async def run_while_busy(*jobs: tuple[int, Trigger]) -> list[int]:
    """NAME(1) runs and blocks; `jobs` are submitted meanwhile; returns the order things ran."""
    started = asyncio.Event()
    release = asyncio.Event()
    ran = []

    async def run(m, t):
        ran.append(m.message_id)
        started.set()
        await release.wait()

    c = ReplyCoordinator()
    first = asyncio.create_task(c.submit(cmsg(1), Trigger.NAME, run))
    await started.wait()
    for mid, trigger in jobs:
        await c.submit(cmsg(mid), trigger, run)
    release.set()
    await first
    return ran


async def test_context_waits_in_its_own_slot():
    ran = await run_while_busy(
        (2, Trigger.CONTEXT),  # context slot
        (3, Trigger.NAME),  # direct slot
        (4, Trigger.RANDOM),  # dropped
        (5, Trigger.CONTEXT),  # replaces m2
        (6, Trigger.MENTION),  # replaces m3
    )
    assert ran == [1, 6, 5]


async def test_context_runs_when_no_direct_job_is_pending():
    assert await run_while_busy((2, Trigger.CONTEXT)) == [1, 2]
