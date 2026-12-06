import re
from collections import OrderedDict, deque
from collections.abc import Iterable
from dataclasses import replace

from mimicbot.dto import ChatMessage, CorpusEntry
from mimicbot.llm.prompt import format_line

_MEDIA_ONLY = re.compile(r"^\[[^\]]*\]$")  # "[sticker 😂]" — nothing the bot could say in text


def label_persona(msg: ChatMessage, persona_id: int, label: str) -> ChatMessage:
    """Show the persona under `label` (their export name may be anything), like the live prompt does."""
    return replace(msg, name=label) if msg.user_id == persona_id else msg


def build_persona_corpus(
    messages: Iterable[ChatMessage],
    persona_id: int,
    label: str,
    source: str,
    context_size: int = 3,
    window: int = 5000,
) -> list[CorpusEntry]:
    """One entry per text message of the persona. Context = the message they replied to (if it
    is among the last `window` messages), else the `context_size` messages before theirs."""
    recent: OrderedDict[int, ChatMessage] = OrderedDict()
    previous: deque[ChatMessage] = deque(maxlen=context_size)
    entries: list[CorpusEntry] = []
    for msg in messages:
        text = msg.text.strip()
        if msg.user_id == persona_id and text and not _MEDIA_ONLY.match(text):
            target = recent.get(msg.reply_to) if msg.reply_to is not None else None
            if target is not None:
                context = format_line(label_persona(target, persona_id, label))
            else:
                context = "\n".join(format_line(label_persona(p, persona_id, label)) for p in previous)
            entries.append(CorpusEntry(source, msg.message_id, context, text))
        recent[msg.message_id] = msg
        if len(recent) > window:
            recent.popitem(last=False)
        previous.append(msg)
    return entries
