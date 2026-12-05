from datetime import UTC, datetime

from aiogram.types import (
    Animation,
    Chat,
    Document,
    LivePhoto,
    Message,
    PhotoSize,
    Poll,
    Sticker,
    User,
    Voice,
)

from mimicbot.dto import ChatMessage, Media

GROUP = Chat(id=-100, type="supergroup", title="Група")
MARKO = User(id=1, is_bot=False, first_name="Марко", username="marko")


def tg(message_id=1, text=None, **kwargs):
    kwargs.setdefault("from_user", MARKO)
    return Message(message_id=message_id, date=datetime.now(UTC), chat=GROUP, text=text, **kwargs)


def test_media_placeholder():
    assert Media.PHOTO.placeholder() == "[фото]"
    assert Media.STICKER.placeholder("😂") == "[стікер 😂]"
    assert Media.POLL.placeholder("куди?") == "[опитування: куди?]"
    assert Media.POLL.placeholder(None) == "[опитування]"
    assert Media.OTHER.placeholder() == "[медіа]"


def test_from_aiogram_text_and_reply():
    original = tg(5, "го на матч")
    m = ChatMessage.from_aiogram(tg(6, "остап", reply_to_message=original))
    assert m.reply_to == 5 and m.name == "Марко" and m.username == "marko" and m.user_id == 1
    assert m.text == "остап" and m.date.tzinfo is not None and not m.is_bot


def test_from_aiogram_sticker():
    sticker = Sticker(
        file_id="f",
        file_unique_id="u",
        type="regular",
        width=1,
        height=1,
        is_animated=False,
        is_video=False,
        emoji="😂",
    )
    assert ChatMessage.from_aiogram(tg(sticker=sticker)).text == "[стікер 😂]"


def test_from_aiogram_caption():
    photo = [PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)]
    assert ChatMessage.from_aiogram(tg(photo=photo, caption="дивись")).text == "[фото] дивись"


def test_from_aiogram_gif_is_not_a_file():  # Telegram sets both animation and document for GIFs
    gif = Animation(file_id="f", file_unique_id="u", width=1, height=1, duration=1)
    doc = Document(file_id="f", file_unique_id="u")
    assert ChatMessage.from_aiogram(tg(animation=gif, document=doc)).text == "[гіфка]"


def test_from_aiogram_live_photo_is_a_photo():  # Telegram sets both live_photo and photo
    photo = [PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)]
    live = LivePhoto.model_construct()
    assert ChatMessage.from_aiogram(tg(live_photo=live, photo=photo)).text == "[фото]"
    assert ChatMessage.from_aiogram(tg(live_photo=live, photo=photo, caption="о")).text == "[фото] о"


def test_from_aiogram_voice_and_poll():
    voice = Voice(file_id="f", file_unique_id="u", duration=1)
    poll = Poll.model_construct(id="p", question="куди?")  # only the question matters here
    assert ChatMessage.from_aiogram(tg(voice=voice)).text == "[голосове]"
    assert ChatMessage.from_aiogram(tg(poll=poll)).text == "[опитування: куди?]"


def test_from_aiogram_service_event_has_no_text():
    assert ChatMessage.from_aiogram(tg(new_chat_members=[MARKO])).text == ""


def test_from_aiogram_sender_chat_without_user():  # Review Focus #3
    msg = tg(from_user=None, sender_chat=Chat(id=-5, type="channel", title="Новини"), text="пост")
    m = ChatMessage.from_aiogram(msg)
    assert m.name == "Новини" and m.user_id is None and m.text == "пост"


def test_from_aiogram_anonymous_admin_uses_sender_chat():
    fake = User(id=1087968824, is_bot=True, first_name="Group")  # Telegram's placeholder user
    m = ChatMessage.from_aiogram(tg(from_user=fake, sender_chat=GROUP, text="я адмін"))
    assert m.name == "Група" and m.user_id is None and not m.is_bot
