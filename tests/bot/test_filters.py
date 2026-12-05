import logging
from datetime import UTC, datetime

import pytest
from aiogram.types import Chat, Message, User

from mimicbot.bot.filters import AllowedChat, IsAdmin
from mimicbot.config import Settings
from tests.fakes import FakeBot

GROUP_ID = -1001
OWNER = 7
SETTINGS = Settings(_env_file=None, group_chat_id=GROUP_ID, owner_user_id=OWNER)
MARKO = User(id=1, is_bot=False, first_name="Марко")
OWNER_USER = User(id=OWNER, is_bot=False, first_name="Owner")


def message(chat_id=GROUP_ID, chat_type="supergroup", user=MARKO, **kw):
    return Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=chat_id, type=chat_type, title="Г"),
        from_user=user,
        text="/mimic_status",
        **kw,
    )


@pytest.mark.parametrize(
    ("chat_id", "chat_type", "allowed"),
    [
        (GROUP_ID, "supergroup", True),
        (OWNER, "private", True),
        (5, "private", False),  # someone else's private chat
        (-999, "supergroup", False),  # another group
    ],
)
async def test_allowed_chat(chat_id, chat_type, allowed):
    assert await AllowedChat()(message(chat_id, chat_type), settings=SETTINGS) is allowed


async def test_allowed_chat_logs_each_ignored_chat_once(caplog):
    allowed = AllowedChat()
    with caplog.at_level(logging.INFO, logger="mimicbot.bot.filters"):
        for _ in range(3):
            await allowed(message(-999), settings=SETTINGS)
    assert len([r for r in caplog.records if "-999" in r.getMessage()]) == 1


@pytest.mark.parametrize(
    ("status", "is_admin"),
    [
        ("member", False),
        ("administrator", True),
        ("creator", True),
        ("error", False),
    ],
)
async def test_is_admin_by_member_status(status, is_admin):
    assert await IsAdmin()(message(), bot=FakeBot(member_status=status), settings=SETTINGS) is is_admin


async def test_owner_is_admin_everywhere():
    bot = FakeBot(member_status="member")
    assert await IsAdmin()(message(user=OWNER_USER), bot=bot, settings=SETTINGS)
    assert await IsAdmin()(message(OWNER, "private", user=OWNER_USER), bot=bot, settings=SETTINGS)


async def test_anonymous_admin_of_this_group_is_admin():
    group = Chat(id=GROUP_ID, type="supergroup", title="Г")
    fake = User(id=1087968824, is_bot=True, first_name="Group")
    msg = message(user=fake, sender_chat=group)
    assert await IsAdmin()(msg, bot=FakeBot(member_status="member"), settings=SETTINGS)


async def test_channel_post_is_not_admin():
    channel = Chat(id=-555, type="channel", title="Новини")
    msg = message(user=None, sender_chat=channel)
    assert not await IsAdmin()(msg, bot=FakeBot(member_status="administrator"), settings=SETTINGS)
