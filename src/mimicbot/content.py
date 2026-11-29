from mimicbot.models import ChatMessage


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


def format_line(msg: ChatMessage, reply_to_name: str | None = None, max_len: int = 500) -> str:
    """One prompt line: `Name (@user) → ReplyName: text`. Whitespace is collapsed so
    a multi-line message stays one line; long texts are cut to `max_len` chars."""
    speaker = f"{msg.name} (@{msg.username})" if msg.username else msg.name
    if reply_to_name:
        speaker = f"{speaker} → {reply_to_name}"
    text = " ".join(msg.text.split())
    if len(text) > max_len:
        text = text[:max_len] + "…"
    return f"{speaker}: {text}"
