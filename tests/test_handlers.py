"""Handlers wired as in production: updates go through a Dispatcher with the real routers."""
from datetime import UTC, datetime

import pytest
from aiogram import Dispatcher
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.types import Chat, Message, Update, User

from mimicbot.bot import handlers
from mimicbot.bot.handlers.admin import status_text
from mimicbot.chat_service import BotStatus
from mimicbot.config import Settings
from tests.fakes import FakeBot

GROUP_ID = -1001
OWNER = 7
SETTINGS = Settings(_env_file=None, group_chat_id=GROUP_ID, owner_user_id=OWNER)
MARKO = User(id=1, is_bot=False, first_name="Марко")
OWNER_USER = User(id=OWNER, is_bot=False, first_name="Owner")
STATUS = BotStatus(enabled=True, model="m-1", chance=0.05, used=3, limit=200, stored=42)

dp = Dispatcher()  # routers can be attached only once, so one dispatcher for the module
dp.include_router(handlers.router)


class FakeChatService:
    def __init__(self) -> None:
        self.handled: list[tuple] = []
        self.enabled: list[bool] = []

    async def handle_message(self, chat_id, msg, *, reply_to_user_id, private):
        self.handled.append((chat_id, msg.text, reply_to_user_id, private))

    def set_enabled(self, enabled):
        self.enabled.append(enabled)

    def status(self):
        return STATUS


@pytest.fixture
def chat_service():
    return FakeChatService()


def message(text, chat_id=GROUP_ID, chat_type="supergroup", user=MARKO, **kw):
    return Message(message_id=10, date=datetime.now(UTC), chat=Chat(id=chat_id, type=chat_type),
                   from_user=user, text=text, **kw)


async def feed(msg, chat_service, bot=None):
    bot = bot or FakeBot()
    result = await dp.feed_update(bot, Update(update_id=1, message=msg),
                                  chat_service=chat_service, settings=SETTINGS)
    return result, bot


def replies(bot):
    return [call.text for call in bot.calls]


async def test_group_message_goes_to_chat_service(chat_service):
    original = message("я тут", user=User(id=99, is_bot=True, first_name="MimicBot"))
    await feed(message("ну ок", reply_to_message=original), chat_service)
    assert chat_service.handled == [(GROUP_ID, "ну ок", 99, False)]


async def test_owner_private_chat_is_private(chat_service):
    await feed(message("як справи", chat_id=OWNER, chat_type="private", user=OWNER_USER), chat_service)
    assert chat_service.handled == [(OWNER, "як справи", None, True)]


@pytest.mark.parametrize(("chat_id", "chat_type"), [(-999, "supergroup"), (5, "private")])
async def test_other_chats_ignored(chat_service, chat_id, chat_type):
    result, _ = await feed(message("остап", chat_id=chat_id, chat_type=chat_type), chat_service)
    assert result is UNHANDLED and chat_service.handled == []


async def test_admin_switches_off_and_on(chat_service):
    _, bot = await feed(message("/mimic_off", user=OWNER_USER), chat_service)
    await feed(message("/mimic_on", user=OWNER_USER), chat_service, bot)
    assert chat_service.enabled == [False, True]
    assert replies(bot) == ["Остап мовчить ⛔", "Остап знову на зв'язку ✅"]
    assert chat_service.handled == []  # commands are not chat messages


async def test_admin_status(chat_service):
    _, bot = await feed(message("/mimic_status", user=OWNER_USER), chat_service)
    assert replies(bot) == [status_text(STATUS)]


async def test_non_admin_command_is_swallowed(chat_service):
    _, bot = await feed(message("/mimic_off"), chat_service, FakeBot(member_status="member"))
    assert chat_service.enabled == [] and replies(bot) == []
    assert chat_service.handled == []  # not stored, not answered as Ostap


async def test_group_admin_can_command(chat_service):
    await feed(message("/mimic_off"), chat_service, FakeBot(member_status="administrator"))
    assert chat_service.enabled == [False]


def test_status_text():
    text = status_text(STATUS)
    assert "m-1" in text and "5%" in text and "3/200" in text and "42" in text and "увімкнено" in text
