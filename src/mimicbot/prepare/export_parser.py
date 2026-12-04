from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import ijson

from mimicbot.dto import ChatMessage, Media

# Export `media_type` values. Photos, polls and documents have no media_type, see _placeholder.
_EXPORT_MEDIA = {
    "sticker": Media.STICKER,
    "voice_message": Media.VOICE,
    "video_message": Media.VIDEO_NOTE,
    "animation": Media.ANIMATION,
    "video_file": Media.VIDEO,
    "audio_file": Media.AUDIO,
}


def flatten_text(value: str | list | None) -> str:
    """Telegram export `text` is a string or a list of strings / entity dicts."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    parts: list[str] = []
    for item in value:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict):
            parts.append(str(item.get("text", "")))
    return "".join(parts)


def _user_id(from_id: object) -> int | None:
    """`"user123"` → 123; channels (`"channel5"`) and anything else → None."""
    if isinstance(from_id, str) and from_id.startswith("user"):
        try:
            return int(from_id.removeprefix("user"))
        except ValueError:
            return None
    return None


def _placeholder(raw: dict) -> str:
    if media_type := raw.get("media_type"):
        media = _EXPORT_MEDIA.get(media_type, Media.OTHER)
        return media.placeholder(raw.get("sticker_emoji") if media is Media.STICKER else None)
    if "photo" in raw:
        return Media.PHOTO.placeholder()
    if poll := raw.get("poll"):
        return Media.POLL.placeholder(poll.get("question"))
    if "file" in raw:  # documents have a file but no media_type
        return Media.DOCUMENT.placeholder()
    return ""


def parse_message(raw: dict) -> ChatMessage | None:
    """Export message dict → ChatMessage; None for service events and other non-messages."""
    if raw.get("type") != "message":
        return None
    text = f"{_placeholder(raw)} {flatten_text(raw.get('text'))}".strip()
    return ChatMessage(
        message_id=int(raw["id"]),
        user_id=_user_id(raw.get("from_id")),
        name=raw.get("from") or "?",
        username=None,  # the export has no usernames
        text=text,
        reply_to=raw.get("reply_to_message_id"),
        date=datetime.fromtimestamp(int(raw.get("date_unixtime") or 0), UTC),
    )


def iter_export(path: Path) -> Iterator[ChatMessage]:
    """Stream messages from a Telegram Desktop JSON export without loading it all."""
    with open(path, "rb") as f:
        for raw in ijson.items(f, "messages.item", use_float=True):
            msg = parse_message(raw)
            if msg is not None:
                yield msg


def read_export_chat_id(path: Path) -> int:
    """Export id 1234567890 → Bot API supergroup id -1001234567890."""
    with open(path, "rb") as f:
        export_id = next(ijson.items(f, "id"))
    return int(f"-100{export_id}")
