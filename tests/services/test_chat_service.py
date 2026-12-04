from datetime import UTC, datetime, timedelta

import pytest

from mimicbot.services.budget import RequestBudget
from mimicbot.services.chat_service import ChatService, last_reply_key
from mimicbot.config import Settings
from mimicbot.dto import ChatMessage
from mimicbot.services.triggers import Trigger, TriggerPolicy, build_name_pattern
from tests.fakes import FakeReplyService, FakeSender

GROUP = -1001
OWNER = 7
BOT_ID = 99


def make_service(db, chance=0.0, parts=("йо",), now=None):
    settings = Settings(_env_file=None, group_chat_id=GROUP, owner_user_id=OWNER,
                        random_reply_chance=chance, llm_model="m-1", daily_request_budget=200)
    policy = TriggerPolicy(bot_user_id=BOT_ID, bot_username="mimic_test_bot", namesake_id=1000002,
                           name_pattern=build_name_pattern(["остап"]), random_chance=chance,
                           cooldown=timedelta(minutes=10))
    extra = {"now": now} if now else {}
    return ChatService(db, settings, policy, FakeReplyService(parts), RequestBudget(db, 200, 140),
                       FakeSender(BOT_ID), **extra)


def msg(text, message_id=1, user_id=1, name="Марко"):
    return ChatMessage(message_id=message_id, user_id=user_id, name=name, username=None, text=text,
                       reply_to=None, date=datetime.now(UTC))


async def handle(service, m, chat_id=GROUP, reply_to_user_id=None, private=False):
    await service.handle_message(chat_id, m, reply_to_user_id=reply_to_user_id, private=private)


@pytest.fixture
def service(db):
    return make_service(db)


async def test_name_trigger_replies_and_stores(service, db):
    await handle(service, msg("остап, як ти?"))
    assert service.replies.calls == [(GROUP, 1, Trigger.NAME)]
    assert service.sender.sent == [(GROUP, "йо", 1)]
    assert db.count_messages(GROUP) == 2  # the trigger + the bot's reply
    assert db.get_message(GROUP, 1001).is_bot


async def test_only_first_part_is_a_reply(db):
    service = make_service(db, parts=["а", "б"])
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


async def test_disabled_stores_but_stays_silent(service, db):
    service.set_enabled(False)
    await handle(service, msg("остап"))
    assert service.replies.calls == [] and db.count_messages(GROUP) == 1
    service.set_enabled(True)
    await handle(service, msg("остап", message_id=2))
    assert len(service.replies.calls) == 1


async def test_random_chance_comes_from_settings_only(db):
    db.set_setting("random_chance", "1.0")  # the old /mimic_chance override is ignored
    service = make_service(db, chance=0.0)
    await handle(service, msg("звичайний текст"))
    assert service.replies.calls == []


async def test_random_reply_starts_cooldown(db):
    clock = [datetime(2026, 11, 29, 12, 0, tzinfo=UTC)]
    service = make_service(db, chance=1.0, now=lambda: clock[0])
    await handle(service, msg("звичайний текст", message_id=1))
    clock[0] += timedelta(minutes=5)
    await handle(service, msg("ще текст", message_id=2))
    clock[0] += timedelta(minutes=6)
    await handle(service, msg("і ще", message_id=3))
    assert [c[1:] for c in service.replies.calls] == [(1, Trigger.RANDOM), (3, Trigger.RANDOM)]


async def test_cooldown_is_per_chat(db):  # owner testing in private must not mute the group
    service = make_service(db, chance=1.0, now=lambda: datetime(2026, 11, 29, 12, 0, tzinfo=UTC))
    await handle(service, msg("тест", user_id=OWNER), chat_id=OWNER, private=True)
    await handle(service, msg("звичайний текст", message_id=2))
    assert [c[0] for c in service.replies.calls] == [OWNER, GROUP]


async def test_message_without_text_not_stored(service, db):
    await handle(service, msg(""))
    assert db.count_messages(GROUP) == 0 and service.replies.calls == []


async def test_sender_is_remembered(service, db):
    await handle(service, msg("привіт", user_id=5, name="Ярема"))
    row = db.conn.execute("SELECT name FROM users WHERE user_id = 5").fetchone()
    assert row == ("Ярема",)


async def test_status(service, db):
    await handle(service, msg("привіт"))
    service.set_enabled(False)
    status = service.status()
    assert (status.enabled, status.model, status.chance, status.used, status.limit, status.stored) == (
        False, "m-1", 0.0, 0, 200, 1)


async def test_empty_answer_sends_nothing(db):
    service = make_service(db, parts=[])
    await handle(service, msg("остап"))
    assert service.sender.sent == [] and db.get_setting(last_reply_key(GROUP)) is None


async def test_send_failing_halfway_keeps_what_was_sent(db, caplog):
    service = make_service(db, parts=["а", "б", "в"])
    real_send = service.sender.send

    async def flaky_send(chat_id, text, reply_to):
        if text == "б":
            raise RuntimeError("telegram is down")
        return await real_send(chat_id, text, reply_to)

    service.sender.send = flaky_send
    await handle(service, msg("остап"))  # the coordinator logs the error, nothing raises
    assert service.sender.sent == [(GROUP, "а", 1)]
    assert db.count_messages(GROUP) == 2 and db.get_setting(last_reply_key(GROUP)) is not None
    assert "reply job for message 1 failed" in caplog.text
