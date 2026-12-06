"""Handlers wired as in production: updates go through a Dispatcher with the real routers."""

from datetime import UTC, datetime, timedelta

import pytest
from aiogram import Dispatcher
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.types import Chat, Message, Update, User

from mimicbot.bot import handlers
from mimicbot.bot.delivery import TelegramSender
from mimicbot.bot.handlers.admin import status_text
from mimicbot.config import Settings
from mimicbot.dto import BotStatus
from mimicbot.services.budget import RequestBudget
from mimicbot.services.chat_service import ChatService
from mimicbot.services.triggers import TriggerPolicy, build_name_pattern
from tests.fakes import FakeBot, FakeReplyService

GROUP_ID = -1001
OWNER = 7
SETTINGS = Settings(_env_file=None, group_chat_id=GROUP_ID, owner_user_id=OWNER, persona_name="Sam")
MARKO = User(id=1, is_bot=False, first_name="Марко")
OWNER_USER = User(id=OWNER, is_bot=False, first_name="Owner")
STATUS = BotStatus(enabled=True, model="m-1", chance=0.05, used=3, limit=200, stored=42, context_replies=True)
REFUSAL = "Nope."  # ignore_other_mimic_commands' answer to any /mimic_… command it doesn't run

dp = Dispatcher()  # routers can be attached only once, so one dispatcher for the module
dp.include_router(handlers.router)


class FakeChatService:
    def __init__(self) -> None:
        self.handled: list[tuple] = []
        self.enabled: list[bool] = []

    async def handle_message(self, chat_id, msg, *, reply_to_user_id, private):
        self.handled.append((chat_id, msg.text, reply_to_user_id, private))

    async def set_enabled(self, enabled):
        self.enabled.append(enabled)

    async def status(self):
        return STATUS


@pytest.fixture
def chat_service():
    return FakeChatService()


def message(text, chat_id=GROUP_ID, chat_type="supergroup", user=MARKO, **kw):
    return Message(
        message_id=10, date=datetime.now(UTC), chat=Chat(id=chat_id, type=chat_type), from_user=user, text=text, **kw
    )


async def feed(msg, chat_service, bot=None):
    bot = bot or FakeBot()
    result = await dp.feed_update(bot, Update(update_id=1, message=msg), chat_service=chat_service, settings=SETTINGS)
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
    assert replies(bot) == ["Sam is quiet now ⛔", "Sam is back ✅"]
    assert chat_service.handled == []  # commands are not chat messages


async def test_admin_status(chat_service):
    _, bot = await feed(message("/mimic_status", user=OWNER_USER), chat_service)
    assert replies(bot) == [status_text(STATUS)]


async def test_non_admin_command_is_refused(chat_service):
    _, bot = await feed(message("/mimic_off"), chat_service, FakeBot(member_status="member"))
    assert chat_service.enabled == [] and replies(bot) == [REFUSAL]
    assert chat_service.handled == []  # not stored, not answered as Ostap


async def test_group_admin_can_command(chat_service):
    await feed(message("/mimic_off"), chat_service, FakeBot(member_status="administrator"))
    assert chat_service.enabled == [False]


async def test_command_with_bot_mention(chat_service):  # what the "/" menu sends in groups
    await feed(message("/mimic_off@mimic_test_bot", user=OWNER_USER), chat_service)
    _, bot = await feed(message("/mimic_off@mimic_test_bot"), chat_service, FakeBot(member_status="member"))
    assert chat_service.enabled == [False] and replies(bot) == [REFUSAL] and chat_service.handled == []


@pytest.mark.parametrize("text", ["/mimic_chance 5", "/MIMIC_OFF", "/mimic_off@OtherBot"])
async def test_other_mimic_commands_are_refused(chat_service, text):
    _, bot = await feed(message(text, user=OWNER_USER), chat_service)
    assert chat_service.handled == [] and chat_service.enabled == [] and replies(bot) == [REFUSAL]


async def test_admin_of_a_foreign_group_cannot_switch_off(chat_service):
    bot = FakeBot(member_status="creator")
    result, _ = await feed(message("/mimic_off", chat_id=-999), chat_service, bot)
    assert result is UNHANDLED and chat_service.enabled == []


async def test_real_chat_service_answers_through_telegram(uow):
    """Wiring check with the real ChatService and TelegramSender (only LLM and Bot API faked)."""
    bot = FakeBot()

    async def no_sleep(seconds):
        pass

    policy = TriggerPolicy(
        bot_user_id=bot.id,
        bot_username="mimic_test_bot",
        namesake_ids=frozenset({1000002}),
        name_pattern=build_name_pattern(["остап"]),
        random_chance=0.0,
        cooldown=timedelta(minutes=10),
    )
    service = ChatService(
        uow,
        SETTINGS,
        policy,
        FakeReplyService(["йо"]),
        RequestBudget(uow, 200, 140),
        TelegramSender(bot, sleep=no_sleep),
    )
    await feed(message("остап, ти тут?"), service, bot)
    assert [m["text"] for m in bot.sent] == ["йо"] and bot.sent[0]["reply_parameters"].message_id == 10
    async with uow() as u:
        assert await u.messages.count(GROUP_ID) == 2


def test_status_text():
    text = status_text(STATUS)
    assert text.splitlines() == [
        "MimicBot: on ✅",
        "Model: m-1",
        "Random replies: 5%",
        "LLM requests today: 3/200",
        "Stored messages: 42",
        "Context replies: on",
    ]
