import re
from collections.abc import Sequence
from dataclasses import replace

from mimicbot.dto import ChatMessage, CorpusEntry
from mimicbot.llm.persona import GUARDRAILS

ROLE_INTRO = """\
You are Ostap (Остап), a member of this Telegram group chat. You are away for a while, but you \
still drop into the chat and talk with your friends as yourself."""

OUTPUT_RULES = """\
- Write in Ukrainian, exactly the way Ostap does: his slang, casing, punctuation and emoji habits \
from the profile and the examples.
- Keep it short, like the examples: usually a few words, at most a sentence or two.
- Write 1 to 3 lines. Each line is sent as a separate Telegram message.
- Output only the message text: no name prefix like "Ostap:", no quotes, no explanations."""

NO_FACTS = "Known facts: none — stay vague about your real life."

PERSONA_LABEL = "Ostap"  # how the bot's own messages are shown to the model

ADDRESS_CHECK = """\
You read a Telegram group chat. Ostap (Остап) is one of its members; his messages are labelled "Ostap".
Decide whether the latest message from {sender} is aimed at Ostap: talking to him, answering or \
reacting to what he said, insulting, teasing or asking him. Several messages {sender} sent in a row \
count as one.
Answer NO if it is aimed at someone else, or if they are talking about Ostap to other people.
Answer with exactly one word: YES or NO."""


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


def prompt_line(msg: ChatMessage, reply_target: ChatMessage | None, bot_user_id: int | None) -> str:
    """`format_line` with the bot's own messages (and replies to them) shown as Ostap."""

    def shown(m: ChatMessage) -> ChatMessage:
        if bot_user_id is not None and m.user_id == bot_user_id:
            return replace(m, name=PERSONA_LABEL, username=None)
        return m

    return format_line(shown(msg), shown(reply_target).name if reply_target else None)


def build_messages(
    *,
    profile: str,
    facts: str,
    notes: Sequence[tuple[str, str]],
    examples: Sequence[CorpusEntry],
    history: Sequence[str],
    trigger_line: str,
) -> list[dict[str, str]]:
    system = "\n\n".join(
        [
            ROLE_INTRO,
            "## How Ostap writes\n" + (profile.strip() or "(no profile yet — copy the style of the examples)"),
            "## Rules\n" + GUARDRAILS,
            "## Known facts about Ostap\n" + (facts.strip() or NO_FACTS),
            "## Output\n" + OUTPUT_RULES,
        ]
    )

    sections: list[str] = []
    if notes:
        sections.append("## People in this chat\n" + "\n".join(f"{name}: {note}" for name, note in notes))
    if examples:
        shown = "\n\n".join(f"{e.context}\nOstap: {e.reply}" for e in examples)
        sections.append("## How Ostap answered similar messages before\n" + shown)
    if history:
        sections.append("## Recent chat (oldest first)\n" + "\n".join(history))
    sections.append("Reply as Ostap to:\n" + trigger_line)

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n\n".join(sections)},
    ]


def build_address_check_messages(history: Sequence[str], sender_name: str) -> list[dict[str, str]]:
    """The yes/no question "is the latest message from `sender_name` aimed at Ostap?"."""
    chat = "## Chat (oldest first)\n" + "\n".join(history)
    return [
        {"role": "system", "content": ADDRESS_CHECK.format(sender=sender_name)},
        {"role": "user", "content": f"{chat}\n\nIs the latest message from {sender_name} aimed at Ostap?"},
    ]


def is_yes(text: str) -> bool:
    """The check's answer: its first word is YES (any case; punctuation, quotes and markdown
    around it allowed)."""
    words = (text or "").split()
    return bool(words) and words[0].strip(".,!:;*`'\"«»“”").upper() == "YES"


_SPEAKER_PREFIX = re.compile(r"^(ostap|остап|остап|а)\s*:\s*", re.IGNORECASE)
_QUOTES = {'"': '"', "«": "»", "“": "”", "'": "'"}


def split_reply(text: str, max_parts: int = 3) -> list[str]:
    """LLM output → up to `max_parts` messages, one per non-empty line, cleaned of
    `Ostap:` prefixes and wrapping quotes."""
    parts: list[str] = []
    for line in (text or "").splitlines():
        line = _SPEAKER_PREFIX.sub("", line.strip()).strip()
        if len(line) >= 2 and _QUOTES.get(line[0]) == line[-1]:
            line = line[1:-1].strip()
        if line:
            parts.append(line)
    return parts[:max_parts]
