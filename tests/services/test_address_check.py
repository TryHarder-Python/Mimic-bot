from datetime import UTC, date, datetime, timedelta

import pytest

from mimicbot.dto import ChatMessage
from mimicbot.llm.client import LLMError
from mimicbot.services.address_check import AddressCheck
from mimicbot.services.budget import RequestBudget
from tests.fakes import FakeLLM

CHAT = -1001
TODAY = date(2026, 12, 6)
T0 = datetime(2026, 12, 6, 11, 5, tzinfo=UTC)
BOT_ID = 99


def msg(mid, text, user_id=5, name="Myroslava M", is_bot=False):
    return ChatMessage(mid, user_id, name, None, text, None, T0 + timedelta(seconds=mid), is_bot)


async def seed(uow, msgs):
    async with uow() as u:
        await u.messages.add_many(CHAT, msgs)
        await u.commit()


def make(uow, llm):
    budget = RequestBudget(uow, daily_limit=10, random_limit=7)
    return AddressCheck(uow, llm, budget, bot_user_id=BOT_ID, persona_name="Sam", today=lambda: TODAY), budget


BURST = [
    msg(1, "та я заєбався", user_id=BOT_ID, name="MimicBot", is_bot=True),
    msg(2, "Сука"),
    msg(3, "Сутулая"),
]


async def test_yes_means_addressed(uow):
    await seed(uow, BURST)
    llm = FakeLLM("YES")
    check, budget = make(uow, llm)
    assert await check.is_addressed(CHAT, BURST[-1]) is True
    user = llm.calls[0][1]["content"]
    assert "Sam: та я заєбався" in user and "Myroslava M: Сука\nMyroslava M: Сутулая" in user
    assert "MimicBot" not in user
    assert await budget.used(TODAY) == 1


@pytest.mark.parametrize("answer", ["NO", "", "maybe"])
async def test_anything_but_yes_is_no(uow, answer):
    await seed(uow, BURST)
    check, _ = make(uow, FakeLLM(answer))
    assert await check.is_addressed(CHAT, BURST[-1]) is False


async def test_llm_error_means_no(uow):
    await seed(uow, BURST)
    check, budget = make(uow, FakeLLM(side_effects=[LLMError("429")]))
    assert await check.is_addressed(CHAT, BURST[-1]) is False
    assert await budget.used(TODAY) == 1


async def test_no_call_after_the_random_cutoff(uow):
    await seed(uow, BURST)
    llm = FakeLLM("YES")
    check, budget = make(uow, llm)
    for _ in range(7):
        await budget.record(TODAY)
    assert await check.is_addressed(CHAT, BURST[-1]) is False
    assert llm.calls == []


async def test_check_is_anchored_at_the_burst(uow):  # Review Focus 5
    await seed(uow, [msg(i, f"повідомлення-{i:02d}") for i in range(1, 31)])
    llm = FakeLLM("NO")
    check, _ = make(uow, llm)
    await check.is_addressed(CHAT, msg(25, "повідомлення-25"))
    user = llm.calls[0][1]["content"]
    assert "повідомлення-25" in user and "повідомлення-06" in user
    assert "повідомлення-26" not in user and "повідомлення-05" not in user  # 20 lines ending at 25
