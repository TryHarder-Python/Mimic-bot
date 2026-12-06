from datetime import UTC, date, datetime, timedelta

import pytest

from mimicbot.config import Settings
from mimicbot.dto import ChatMessage, CorpusEntry
from mimicbot.llm.client import LLMError
from mimicbot.services.budget import RequestBudget
from mimicbot.services.reply_service import ReplyService
from mimicbot.services.triggers import Trigger
from tests.fakes import FakeLLM, FakeRetriever

CHAT = -100
TODAY = date(2026, 11, 18)
T0 = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)
NAMES = {1: "Ярема", 2: "Марко", 99: "MimicBot"}


def msg(mid, user_id=1, text="hi", reply_to=None, is_bot=False):
    return ChatMessage(mid, user_id, NAMES.get(user_id, "?"), None, text, reply_to, T0 + timedelta(seconds=mid), is_bot)


async def seed(uow, msgs, chat_id=CHAT):
    async with uow() as u:
        await u.messages.add_many(chat_id, msgs)
        await u.commit()


async def set_notes(uow, notes):
    async with uow() as u:
        for user_id, note in notes.items():
            await u.notes.set(user_id, note)
        await u.commit()


@pytest.fixture
def make_service(uow, tmp_path):
    def make(llm, retriever=None, limit=10, bot_user_id=None):
        settings = Settings(
            _env_file=None, data_dir=tmp_path, daily_request_budget=limit, persona_name="Sam", chat_language="Ukrainian"
        )
        budget = RequestBudget(uow, daily_limit=limit, random_limit=limit)
        service = ReplyService(
            uow, retriever or FakeRetriever(), llm, budget, settings, today=lambda: TODAY, bot_user_id=bot_user_id
        )
        return service, budget

    return make


async def test_generate_happy_path(uow, make_service):
    await seed(uow, [msg(1, 1, "го на матч"), msg(2, 2, "остап, як справи?", reply_to=1)])
    llm = FakeLLM("та норм\nа ти?")
    retriever = FakeRetriever([CorpusEntry("export", 5, "Ярема: як ти", "норм")])
    service, budget = make_service(llm, retriever)
    parts = await service.generate(CHAT, msg(2, 2, "остап, як справи?", reply_to=1), Trigger.NAME)
    assert parts == ["та норм", "а ти?"]
    user = llm.calls[0][1]["content"]
    assert "Марко → Ярема: остап, як справи?" in user and "Sam: норм" in user
    assert "го на матч" in retriever.queries[0][0] and "остап, як справи?" in retriever.queries[0][0]
    assert await budget.used(TODAY) == 1


async def test_generate_reply_target_outside_window(uow, make_service):
    """The replied-to message is older than the context window: still found and named."""
    await seed(
        uow,
        [
            msg(1, 1, "давно було"),
            *[msg(i, 2, f"m{i}") for i in range(2, 70)],
            msg(70, 2, "остап, пам'ятаєш?", reply_to=1),
        ],
    )
    llm = FakeLLM("ага")
    service, _ = make_service(llm)
    await service.generate(CHAT, msg(70, 2, "остап, пам'ятаєш?", reply_to=1), Trigger.NAME)
    assert "Марко → Ярема: остап, пам'ятаєш?" in llm.calls[0][1]["content"]


async def test_generate_budget_exhausted_skips_llm(uow, make_service):
    await seed(uow, [msg(1, 1, "остап")])
    llm = FakeLLM("йо")
    service, _ = make_service(llm, limit=0)
    assert await service.generate(CHAT, msg(1, 1, "остап"), Trigger.NAME) == []
    assert llm.calls == []


async def test_generate_llm_error_is_silent(uow, make_service):
    await seed(uow, [msg(1, 1, "остап")])
    service, _ = make_service(FakeLLM(side_effects=[LLMError("429")]))
    assert await service.generate(CHAT, msg(1, 1, "остап"), Trigger.NAME) == []


async def test_generate_empty_llm_output(uow, make_service):
    await seed(uow, [msg(1, 1, "остап")])
    service, _ = make_service(FakeLLM(""))
    assert await service.generate(CHAT, msg(1, 1, "остап"), Trigger.NAME) == []


async def test_generate_notes_sender_first(uow, make_service):
    await set_notes(uow, {1: "note-one", 2: "note-two"})
    # the trigger (from 2) is older than user 1's latest message: sender must still come first
    await seed(uow, [msg(1, 2, "остап?"), msg(2, 1, "a"), msg(3, 1, "b")])
    llm = FakeLLM("ок")
    service, _ = make_service(llm)
    await service.generate(CHAT, msg(1, 2, "остап?"), Trigger.NAME)
    user = llm.calls[0][1]["content"]
    assert user.index("Марко: note-two") < user.index("Ярема: note-one")


async def test_generate_uses_stored_profile(uow, make_service):
    await seed(uow, [msg(1, 1, "остап")])
    async with uow() as u:
        await u.state.set_profile("PROFILE-FROM-DB")
        await u.commit()
    llm = FakeLLM("ок")
    service, _ = make_service(llm)
    await service.generate(CHAT, msg(1, 1, "остап"), Trigger.NAME)
    assert "PROFILE-FROM-DB" in llm.calls[0][0]["content"]


async def test_generate_shows_own_messages_as_persona(uow, make_service):
    await seed(uow, [msg(1, 99, "я тут", is_bot=True), msg(2, 1, "ну ок", reply_to=1)])
    llm = FakeLLM("ок")
    service, _ = make_service(llm, bot_user_id=99)
    await service.generate(CHAT, msg(2, 1, "ну ок", reply_to=1), Trigger.REPLY_TO_BOT)
    user = llm.calls[0][1]["content"]
    assert "Sam: я тут" in user and "Ярема → Sam: ну ок" in user and "MimicBot" not in user


class WritingLLM(FakeLLM):
    """Stores a message while "thinking", like another handler would."""

    def __init__(self, uow, response):
        super().__init__(response)
        self.uow = uow

    async def complete(self, messages):
        async with self.uow() as u:
            await u.messages.add(CHAT, msg(50, 2, "інше"))
            await u.commit()
        return await super().complete(messages)


async def test_llm_call_runs_with_no_write_transaction_open(uow, make_service):  # Review Focus 1
    await seed(uow, [msg(1, 1, "остап")])
    service, _ = make_service(WritingLLM(uow, "ок"))
    assert await service.generate(CHAT, msg(1, 1, "остап"), Trigger.NAME) == ["ок"]
