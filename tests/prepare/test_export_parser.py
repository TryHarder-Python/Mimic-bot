from pathlib import Path

from mimicbot.dto import ChatMessage
from mimicbot.prepare.export_parser import flatten_text, iter_export, parse_message, read_export_chat_id

FIXTURE = Path(__file__).parents[1] / "fixtures" / "mini_export.json"


def test_parse_sticker_without_text_key():  # Review Focus #2
    raw = {
        "id": 3,
        "type": "message",
        "date_unixtime": "1752431360",
        "from": "A",
        "from_id": "user7",
        "media_type": "sticker",
        "sticker_emoji": "😂",
    }
    assert parse_message(raw).text == "[sticker 😂]"


def test_parse_service_and_channel():
    assert parse_message({"id": 1, "type": "service"}) is None
    m = parse_message(
        {"id": 2, "type": "message", "date_unixtime": "1", "from": "News", "from_id": "channel5", "text": "hey"}
    )
    assert m.user_id is None and m.name == "News"


def test_parse_photo_caption_poll_and_document():
    photo = parse_message(
        {
            "id": 5,
            "type": "message",
            "date_unixtime": "1",
            "from": "A",
            "from_id": "user1",
            "photo": "p.jpg",
            "text": "дивіться",
        }
    )
    poll = parse_message(
        {
            "id": 6,
            "type": "message",
            "date_unixtime": "1",
            "from": "A",
            "from_id": "user1",
            "text": "",
            "poll": {"question": "куди?"},
        }
    )
    doc = parse_message(
        {
            "id": 7,
            "type": "message",
            "date_unixtime": "1",
            "from": "A",
            "from_id": "user1",
            "text": "",
            "file": "f.pdf",
            "mime_type": "application/pdf",
        }
    )
    assert photo.text == "[photo] дивіться"
    assert poll.text == "[poll: куди?]"
    assert doc.text == "[file]"


def test_parse_reply_date_and_user_id():
    m = parse_message(
        {
            "id": 8,
            "type": "message",
            "date_unixtime": "1767521220",
            "from": None,
            "from_id": "user1000001",
            "reply_to_message_id": 2,
            "text": "та",
        }
    )
    assert m.user_id == 1000001 and m.reply_to == 2 and m.name == "?"
    assert m.date.tzinfo is not None and int(m.date.timestamp()) == 1767521220


def test_iter_export_fixture():
    msgs = list(iter_export(FIXTURE))
    assert all(isinstance(m, ChatMessage) for m in msgs)
    assert sum(m.user_id == 1000001 for m in msgs) == 3
    assert read_export_chat_id(FIXTURE) == -10042


def test_parse_voice_and_unknown_media_type():
    voice = parse_message(
        {
            "id": 9,
            "type": "message",
            "date_unixtime": "1",
            "from": "A",
            "from_id": "user1",
            "media_type": "voice_message",
            "text": "",
        }
    )
    weird = parse_message(
        {
            "id": 10,
            "type": "message",
            "date_unixtime": "1",
            "from": "A",
            "from_id": "user1",
            "media_type": "hologram",
            "text": "о",
        }
    )
    assert voice.text == "[voice message]" and weird.text == "[media] о"


def test_flatten_text_entities():
    assert flatten_text(["hi ", {"type": "mention", "text": "@x"}]) == "hi @x"
    assert flatten_text(None) == ""
