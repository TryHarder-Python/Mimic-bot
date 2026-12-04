import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest

from mimicbot.budget import RequestBudget
from mimicbot.config import Settings
from mimicbot.llm import LLMError
from mimicbot.models import ChatMessage, CorpusEntry
from mimicbot.reply_service import ReplyCoordinator, ReplyService
from mimicbot.triggers import Trigger
from tests.fakes import FakeLLM, FakeRetriever

CHAT = -100
TODAY = date(2026, 11, 18)
T0 = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)
NAMES = {1: "Ярема", 2: "Марко", 99: "MimicBot"}


def msg(mid, user_id=1, text="hi", reply_to=None, is_bot=False):
    return ChatMessage(mid, user_id, NAMES.get(user_id, "?"), None, text, reply_to, T0 + timedelta(seconds=mid), is_bot)


@pytest.fixture
def make_service(db, tmp_path):
    def make(llm, retriever=None, limit=10, bot_user_id=None):
        settings = Settings(_env_file=None, data_dir=tmp_path, daily_request_budget=limit)
        budget = RequestBudget(db, daily_limit=limit, random_limit=limit)
        service = ReplyService(db, retriever or FakeRetriever(), llm, budget, settings,
                               today=lambda: TODAY, bot_user_id=bot_user_id)
        return service, budget
    return make


async def test_generate_happy_path(db, make_service):
    db.add_messages(CHAT, [msg(1, 1, "го на матч"), msg(2, 2, "остап, як справи?", reply_to=1)])
    llm = FakeLLM("та норм\nа ти?")
    retriever = FakeRetriever([CorpusEntry("export", 5, "Ярема: як ти", "норм")])
    service, budget = make_service(llm, retriever)
    parts = await service.generate(CHAT, db.get_message(CHAT, 2), Trigger.NAME)
    assert parts == ["та норм", "а ти?"]
    user = llm.calls[0][1]["content"]
    assert "Марко → Ярема: остап, як справи?" in user and "Ostap: норм" in user
    assert "го на матч" in retriever.queries[0][0] and "остап, як справи?" in retriever.queries[0][0]
    assert budget.used(TODAY) == 1


async def test_generate_budget_exhausted_skips_llm(db, make_service):
    db.add_message(CHAT, msg(1, 1, "остап"))
    llm = FakeLLM("йо")
    service, _ = make_service(llm, limit=0)
    assert await service.generate(CHAT, db.get_message(CHAT, 1), Trigger.NAME) == []
    assert llm.calls == []


async def test_generate_llm_error_is_silent(db, make_service):
    db.add_message(CHAT, msg(1, 1, "остап"))
    service, _ = make_service(FakeLLM(side_effects=[LLMError("429")]))
    assert await service.generate(CHAT, db.get_message(CHAT, 1), Trigger.NAME) == []


async def test_generate_empty_llm_output(db, make_service):  # Review Focus #1
    db.add_message(CHAT, msg(1, 1, "остап"))
    service, _ = make_service(FakeLLM(""))
    assert await service.generate(CHAT, db.get_message(CHAT, 1), Trigger.NAME) == []


async def test_generate_notes_sender_first(db, make_service):
    db.set_note(1, "note-one")
    db.set_note(2, "note-two")
    # the trigger (from 2) is older than user 1's latest message: sender must still come first
    db.add_messages(CHAT, [msg(1, 2, "остап?"), msg(2, 1, "a"), msg(3, 1, "b")])
    llm = FakeLLM("ок")
    service, _ = make_service(llm)
    await service.generate(CHAT, db.get_message(CHAT, 1), Trigger.NAME)
    user = llm.calls[0][1]["content"]
    assert user.index("Марко: note-two") < user.index("Ярема: note-one")


async def test_generate_shows_own_messages_as_persona(db, make_service):
    db.add_messages(CHAT, [msg(1, 99, "я тут", is_bot=True), msg(2, 1, "ну ок", reply_to=1)])
    llm = FakeLLM("ок")
    service, _ = make_service(llm, bot_user_id=99)
    await service.generate(CHAT, db.get_message(CHAT, 2), Trigger.REPLY_TO_BOT)
    user = llm.calls[0][1]["content"]
    assert "Ostap: я тут" in user and "Ярема → Ostap: ну ок" in user and "MimicBot" not in user


def cmsg(mid):
    return msg(mid)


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
    await c.submit(cmsg(2), Trigger.RANDOM, run)   # dropped
    await c.submit(cmsg(3), Trigger.NAME, run)     # pending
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
