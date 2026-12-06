from enum import StrEnum


class Media(StrEnum):
    """Non-text content of a message. The value is what the model sees instead of the file."""

    STICKER = "sticker"
    PHOTO = "photo"
    VOICE = "voice message"
    VIDEO_NOTE = "video message"
    ANIMATION = "GIF"
    VIDEO = "video"
    AUDIO = "audio"
    DOCUMENT = "file"
    POLL = "poll"
    OTHER = "media"

    def placeholder(self, detail: str | None = None) -> str:
        """`[photo]`, `[sticker 😂]`, `[poll: where?]`."""
        if not detail:
            return f"[{self}]"

        separator = ": " if self is Media.POLL else " "
        return f"[{self}{separator}{detail}]"
