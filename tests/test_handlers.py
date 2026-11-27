import re
from datetime import UTC, datetime, timedelta

import pytest
from aiogram.types import Chat, Message, User

from mimicbot.bot import delivery, handlers
from mimicbot.config import Settings
from mimicbot.reply_service import ReplyCoordinator
from mimicbot.triggers import Trigger, TriggerPolicy, build_name_pattern
from tests.fakes import FakeBot

GROUP_ID = -1001
OWNER = 7
MARKO = User(id=1, is_bot=False, first_name="Марко")


class FakeService:
    def __init__(self, parts):
        self.parts, self.calls = parts, []

    async def generate(self, chat_id, msg, trigger):
        self.calls.append((chat_id, msg.message_id, trigger))
        return self.parts


@pytest.fixture
def env(db, monkeypatch):
    monkeypatch.setattr(delivery, "typing_delay", lambda text: 0)
    bot = FakeBot()
    deps = dict(
        bot=bot, db=db, me=bot.me, service=FakeService(["йо"]), coordinator=ReplyCoordinator(),
        settings=Settings(_env_file=None, group_chat_id=GROUP_ID, owner_user_id=OWNER, bot_token="1:x"),
        policy=TriggerPolicy(bot_user_id=bot.me.id, namesake_id=1000002,
                             name_pattern=build_name_pattern(["остап"]), random_chance=0.0,
                             cooldown=timedelta(minutes=10)),
    )
    return deps


def message(text, chat_id=GROUP_ID, chat_type="supergroup", user=MARKO, message_id=1, **kw):
    return Message(message_id=message_id, date=datetime.now(UTC), chat=Chat(id=chat_id, type=chat_type),
                   from_user=user, text=text, **kw)


async def test_name_trigger_replies_and_stores(env):
    await handlers.on_message(message("остап, як ти?"), **env)
    assert env["service"].calls == [(GROUP_ID, 1, Trigger.NAME)]
    assert env["bot"].sent[0]["text"] == "йо" and env["bot"].sent[0]["reply_parameters"].message_id == 1
    assert env["db"].count_messages(GROUP_ID) == 2  # the trigger + the bot's reply


async def test_reply_to_bot_triggers(env):
    bot_msg = message("я тут", user=env["me"], message_id=1)
    await handlers.on_message(message("ну ок", message_id=2, reply_to_message=bot_msg), **env)
    assert env["service"].calls[0][2] is Trigger.REPLY_TO_BOT


async def test_other_chats_ignored(env):
    await handlers.on_message(message("остап", chat_id=-999), **env)
    await handlers.on_message(message("остап", chat_id=5, chat_type="private",
                                      user=User(id=5, is_bot=False, first_name="X")), **env)
    assert env["service"].calls == [] and env["db"].count_messages(-999) == 0


async def test_owner_private_chat_always_answers(env):
    owner = User(id=OWNER, is_bot=False, first_name="Owner")
    await handlers.on_message(message("як справи", chat_id=OWNER, chat_type="private", user=owner), **env)
    assert env["service"].calls == [(OWNER, 1, Trigger.MENTION)]


async def test_disabled_stores_but_stays_silent(env):
    env["db"].set_setting("enabled", "0")
    await handlers.on_message(message("остап"), **env)
    assert env["service"].calls == [] and env["db"].count_messages(GROUP_ID) == 1


async def test_random_chance_override_from_setting(env):
    env["db"].set_setting("random_chance", "1.0")
    await handlers.on_message(message("звичайний текст"), **env)
    assert env["service"].calls[0][2] is Trigger.RANDOM


async def test_mention_case_insensitive(env):
    await handlers.on_message(message("@Mimic_Test_Bot привіт"), **env)
    assert env["service"].calls[0][2] is Trigger.MENTION


async def test_service_message_without_text_not_stored(env):
    joined = message(None, new_chat_members=[MARKO])
    await handlers.on_message(joined, **env)
    assert env["db"].count_messages(GROUP_ID) == 0 and env["service"].calls == []
