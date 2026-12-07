from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from mimicbot.config import Settings
from mimicbot.db.models import SettingModel, UserModel
from mimicbot.dto import ChatMessage
from mimicbot.services.budget import RequestBudget
from mimicbot.services.chat_service import ChatService
from mimicbot.services.triggers import Trigger, TriggerPolicy, build_name_pattern
from tests.fakes import FakeReplyService, FakeSender

GROUP = -1001
OWNER = 7
BOT_ID = 99


def make_service(uow, chance=0.0, parts=("йо",), now=None):
    settings = Settings(
        _env_file=None,
        group_chat_id=GROUP,
        owner_user_id=OWNER,
        random_reply_chance=chance,
        llm_model="m-1",
        daily_request_budget=200,
    )
    policy = TriggerPolicy(
        bot_user_id=BOT_ID,
        bot_username="mimic_test_bot",
        namesake_ids=frozenset({1000002}),
        name_pattern=build_name_pattern(["остап"]),
        random_chance=chance,
        cooldown=timedelta(minutes=10),
    )
    extra = {"now": now} if now else {}
    return ChatService(
        uow, settings, policy, FakeReplyService(parts), RequestBudget(uow, 200, 140), FakeSender(BOT_ID), **extra
    )


def msg(text, message_id=1, user_id=1, name="Марко"):
    return ChatMessage(
        message_id=message_id,
        user_id=user_id,
        name=name,
        username=None,
        text=text,
        reply_to=None,
        date=datetime.now(UTC),
    )


async def handle(service, m, chat_id=GROUP, reply_to_user_id=None, private=False):
    await service.handle_message(chat_id, m, reply_to_user_id=reply_to_user_id, private=private)


async def count(uow, chat_id):
    async with uow() as u:
        return await u.messages.count(chat_id)


async def last_reply_at(uow, chat_id):
    async with uow() as u:
        return await u.state.last_reply_at(chat_id)


@pytest.fixture
def service(uow):
    return make_service(uow)


async def test_name_trigger_replies_and_stores(service, uow):
    await handle(service, msg("остап, як ти?"))
    assert service.replies.calls == [(GROUP, 1, Trigger.NAME)]
    assert service.sender.sent == [(GROUP, "йо", 1)]
    assert await count(uow, GROUP) == 2  # the trigger + the bot's reply
    async with uow() as u:
        assert (await u.messages.get(GROUP, 1001)).is_bot


async def test_only_first_part_is_a_reply(uow):
    service = make_service(uow, parts=["а", "б"])
    await handle(service, msg("остап"))
    assert service.sender.sent == [(GROUP, "а", 1), (GROUP, "б", None)]


async def test_reply_to_bot_triggers(service):
    await handle(service, msg("ну ок", message_id=2), reply_to_user_id=BOT_ID)
    assert service.replies.calls[0][2] is Trigger.REPLY_TO_BOT


async def test_mention_triggers(service):
    await handle(service, msg("@Mimic_Test_Bot привіт"))
    assert service.replies.calls[0][2] is Trigger.MENTION


async def test_owner_private_chat_always_answers(service):
    await handle(service, msg("як справи", user_id=OWNER), chat_id=OWNER, private=True)
    assert service.replies.calls == [(OWNER, 1, Trigger.MENTION)]


async def test_disabled_stores_but_stays_silent(service, uow):
    await service.set_enabled(False)
    await handle(service, msg("остап"))
    assert service.replies.calls == [] and await count(uow, GROUP) == 1
    await service.set_enabled(True)
    await handle(service, msg("остап", message_id=2))
    assert len(service.replies.calls) == 1


async def test_random_chance_comes_from_settings_only(uow, session_factory):
    async with session_factory() as session:  # the old /mimic_chance override is ignored
        session.add(SettingModel(key="random_chance", value="1.0"))
        await session.commit()
    service = make_service(uow, chance=0.0)
    await handle(service, msg("звичайний текст"))
    assert service.replies.calls == []


async def test_random_reply_starts_cooldown(uow):
    clock = [datetime(2026, 11, 29, 12, 0, tzinfo=UTC)]
    service = make_service(uow, chance=1.0, now=lambda: clock[0])
    await handle(service, msg("звичайний текст", message_id=1))
    clock[0] += timedelta(minutes=5)
    await handle(service, msg("ще текст", message_id=2))
    clock[0] += timedelta(minutes=6)
    await handle(service, msg("і ще", message_id=3))
    assert [c[1:] for c in service.replies.calls] == [(1, Trigger.RANDOM), (3, Trigger.RANDOM)]


async def test_cooldown_is_per_chat(uow):  # owner testing in private must not mute the group
    service = make_service(uow, chance=1.0, now=lambda: datetime(2026, 11, 29, 12, 0, tzinfo=UTC))
    await handle(service, msg("тест", user_id=OWNER), chat_id=OWNER, private=True)
    await handle(service, msg("звичайний текст", message_id=2))
    assert [c[0] for c in service.replies.calls] == [OWNER, GROUP]


async def test_message_without_text_not_stored(service, uow):
    await handle(service, msg(""))
    assert await count(uow, GROUP) == 0 and service.replies.calls == []


async def test_sender_is_remembered(service, session_factory):
    await handle(service, msg("привіт", user_id=5, name="Ярема"))
    async with session_factory() as session:
        row = await session.scalar(select(UserModel).filter_by(user_id=5))
    assert row.name == "Ярема"


async def test_status(service):
    await handle(service, msg("привіт"))
    await service.set_enabled(False)
    status = await service.status()
    assert (
        status.enabled,
        status.model,
        status.chance,
        status.used,
        status.limit,
        status.stored,
    ) == (False, "m-1", 0.0, 0, 200, 1)


async def test_empty_answer_sends_nothing(uow):
    service = make_service(uow, parts=[])
    await handle(service, msg("остап"))
    assert service.sender.sent == [] and await last_reply_at(uow, GROUP) is None


async def test_send_failing_halfway_keeps_what_was_sent(uow, caplog):
    service = make_service(uow, parts=["а", "б", "в"])
    real_send = service.sender.send

    async def flaky_send(chat_id, text, reply_to):
        if text == "б":
            raise RuntimeError("telegram is down")
        return await real_send(chat_id, text, reply_to)

    service.sender.send = flaky_send
    await handle(service, msg("остап"))  # the coordinator logs the error, nothing raises
    assert service.sender.sent == [(GROUP, "а", 1)]
    assert await count(uow, GROUP) == 2 and await last_reply_at(uow, GROUP) is not None
    assert "reply job for message 1 failed" in caplog.text


async def test_send_runs_with_no_write_transaction_open(uow):  # Review Focus 1
    service = make_service(uow)
    real_send = service.sender.send

    async def send_while_another_handler_writes(chat_id, text, reply_to):
        async with uow() as u:
            await u.messages.add(GROUP, msg("інше", message_id=50))
            await u.commit()
        return await real_send(chat_id, text, reply_to)

    service.sender.send = send_while_another_handler_writes
    await handle(service, msg("остап"))
    assert service.sender.sent == [(GROUP, "йо", 1)] and await count(uow, GROUP) == 3
