from datetime import UTC, datetime

from aiogram.types import Chat, Message, Sticker, User

from mimicbot.bot.commands import parse_chance, status_text
from mimicbot.bot.convert import from_aiogram
from mimicbot.bot.delivery import deliver, typing_delay
from tests.fakes import FakeBot

GROUP = Chat(id=-100, type="supergroup", title="Група")
MARKO = User(id=1, is_bot=False, first_name="Марко", username="marko")


def tg(message_id=1, text=None, **kwargs):
    kwargs.setdefault("from_user", MARKO)
    return Message(message_id=message_id, date=datetime.now(UTC), chat=GROUP, text=text, **kwargs)


def test_from_aiogram_text_and_reply():
    original = tg(5, "го на матч")
    m = from_aiogram(tg(6, "остап", reply_to_message=original))
    assert m.reply_to == 5 and m.name == "Марко" and m.username == "marko" and m.user_id == 1
    assert m.text == "остап" and m.date.tzinfo is not None and not m.is_bot


def test_from_aiogram_sticker():
    sticker = Sticker(file_id="f", file_unique_id="u", type="regular", width=1, height=1,
                      is_animated=False, is_video=False, emoji="😂")
    assert from_aiogram(tg(sticker=sticker)).text == "[стікер 😂]"


def test_from_aiogram_caption():
    from aiogram.types import PhotoSize
    photo = [PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)]
    assert from_aiogram(tg(photo=photo, caption="дивись")).text == "[фото] дивись"


def test_from_aiogram_sender_chat_without_user():  # Review Focus #3
    msg = tg(from_user=None, sender_chat=Chat(id=-5, type="channel", title="Новини"), text="пост")
    m = from_aiogram(msg)
    assert m.name == "Новини" and m.user_id is None and m.text == "пост"


def test_from_aiogram_anonymous_admin_uses_sender_chat():
    fake = User(id=1087968824, is_bot=True, first_name="Group")  # Telegram's placeholder user
    m = from_aiogram(tg(from_user=fake, sender_chat=GROUP, text="я адмін"))
    assert m.name == "Група" and m.user_id is None and not m.is_bot


def test_typing_delay_bounds():
    assert typing_delay("") == 1.0 and typing_delay("x" * 1000) == 6.0
    assert 1.0 < typing_delay("x" * 60) < 6.0


def test_parse_chance():
    assert parse_chance("5") == 0.05 and parse_chance("101") is None and parse_chance(None) is None
    assert parse_chance("0") == 0.0 and parse_chance("abc") is None and parse_chance("-1") is None


def test_status_text():
    text = status_text(enabled=True, model="m-1", chance=0.05, used=3, limit=200, stored=42)
    assert "m-1" in text and "5%" in text and "3/200" in text and "42" in text


async def test_deliver_sends_parts_and_records(db):
    bot = FakeBot()
    slept = []

    async def no_sleep(seconds):
        slept.append(seconds)

    await deliver(bot, db, -100, 7, ["a", "b"], sleep=no_sleep)
    assert len(bot.sent) == 2 and len(bot.actions) == 2 and len(slept) == 2
    assert bot.sent[0]["reply_parameters"].message_id == 7
    assert "reply_parameters" not in bot.sent[1]
    assert db.count_messages(-100) == 2
    assert db.get_message(-100, 1001).is_bot and db.get_message(-100, 1001).user_id == 99
    assert db.get_setting("last_bot_reply_at") is not None
