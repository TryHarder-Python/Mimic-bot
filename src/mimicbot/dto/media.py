from enum import StrEnum


class Media(StrEnum):
    """Non-text content of a message. The value is what the model sees instead of the file."""

    STICKER = "стікер"
    PHOTO = "фото"
    VOICE = "голосове"
    VIDEO_NOTE = "кружечок"
    ANIMATION = "гіфка"
    VIDEO = "відео"
    AUDIO = "аудіо"
    DOCUMENT = "файл"
    POLL = "опитування"
    OTHER = "медіа"

    def placeholder(self, detail: str | None = None) -> str:
        """`[фото]`, `[стікер 😂]`, `[опитування: куди?]`."""
        if not detail:
            return f"[{self}]"

        separator = ": " if self is Media.POLL else " "
        return f"[{self}{separator}{detail}]"
