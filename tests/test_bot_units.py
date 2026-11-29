from mimicbot.bot.commands import parse_chance, status_text
from mimicbot.bot.delivery import deliver, typing_delay
from tests.fakes import FakeBot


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
