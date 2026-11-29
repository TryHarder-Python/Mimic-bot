from mimicbot.bot.delivery import TelegramSender, typing_delay
from tests.fakes import FakeBot


def test_typing_delay_bounds():
    assert typing_delay("") == 1.0 and typing_delay("x" * 1000) == 6.0
    assert 1.0 < typing_delay("x" * 60) < 6.0


async def test_telegram_sender_types_then_sends():
    bot = FakeBot()
    slept = []

    async def no_sleep(seconds):
        slept.append(seconds)

    sender = TelegramSender(bot, sleep=no_sleep)
    first = await sender.send(-100, "a", reply_to=7)
    await sender.send(-100, "b", reply_to=None)
    assert len(bot.actions) == 2 and len(slept) == 2
    assert bot.sent[0]["reply_parameters"].message_id == 7
    assert bot.sent[0]["reply_parameters"].allow_sending_without_reply
    assert "reply_parameters" not in bot.sent[1]
    assert first.message_id == 1001 and first.user_id == 99 and first.is_bot and first.text == "a"
