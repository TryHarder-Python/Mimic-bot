from datetime import UTC, datetime

from mimicbot.content import flatten_text, format_line, media_placeholder
from mimicbot.models import ChatMessage


def test_flatten_text_entities():
    assert flatten_text(["hi ", {"type": "mention", "text": "@x"}]) == "hi @x"
    assert flatten_text(None) == ""


def test_placeholders():
    assert media_placeholder("sticker", "😂") == "[стікер 😂]"
    assert media_placeholder("voice_message") == "[голосове]"
    assert media_placeholder("weird") == "[медіа]"


def test_format_line_reply_and_truncate():
    m = ChatMessage(1, 5, "Марко", "marko", "x" * 600, 9, datetime.now(UTC))
    line = format_line(m, reply_to_name="Ярема")
    assert line.startswith("Марко (@marko) → Ярема: ")
    assert line.endswith("…") and len(line) < 540


def test_format_line_plain_and_single_line():
    m = ChatMessage(1, 5, "Марко", None, "раз\nдва", None, datetime.now(UTC))
    assert format_line(m) == "Марко: раз два"
