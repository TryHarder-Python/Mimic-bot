import asyncio
import logging
from collections.abc import Sequence

from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.dto import Persona
from mimicbot.llm.client import LLMClient, LLMError

log = logging.getLogger(__name__)

MAX_CONSECUTIVE_FAILURES = 5  # probably out of daily quota: stop, re-run later resumes

PROFILE_PROMPT = """\
Below are all messages written by {name}, a member of a friends' Telegram group, one per line. \
Write a style profile that lets someone imitate them convincingly. Use Markdown with these \
sections: Tone, Vocabulary and slang, Typical length, Casing and punctuation, Emoji, Topics, \
Attitudes, How they address people. In every section quote several of their real phrases verbatim. \
Describe only what the messages show; do not invent facts about their life. Output only the profile.

{name}'s messages:
"""

NOTE_PROMPT = """\
You are helping {name}, a member of a friends' Telegram group, remember who another member is. \
Below are that member's display names and some of their messages, including exchanges with {name} \
(lines with "{name}"). Write a short note in {language}, 2-4 sentences: how people call them (names, \
nicknames), what they usually talk about, how they get along with {name}, running jokes. Use only \
what the messages support. Output only the note.

Display names: {names}

Messages:
{samples}"""


async def generate_profile(llm: LLMClient, persona: Persona, persona_texts: Sequence[str]) -> str:
    text = PROFILE_PROMPT.format(name=persona.name) + "\n".join(t.replace("\n", " ") for t in persona_texts)
    return (await llm.complete([{"role": "user", "content": text}])).strip()


async def generate_notes(
    llm: LLMClient,
    uow: UnitOfWorkFactory,
    people: Sequence[tuple[int, Sequence[str], Sequence[str]]],
    rpm: int,
    persona: Persona,
    force: bool = False,
) -> int:
    """Write a note per `(user_id, names, samples)`. Skips people who already have a note
    (unless `force`), waits 60/rpm s between requests, survives single failures. Each note is
    saved as soon as it arrives, so a stopped run keeps what it already wrote."""
    written = failures = 0
    first_call = True
    async with uow() as u:
        existing = await u.notes.for_users([user_id for user_id, _, _ in people])
    todo = [p for p in people if force or p[0] not in existing]
    for index, (user_id, names, samples) in enumerate(todo, start=1):
        if not first_call:
            await asyncio.sleep(60 / rpm)
        first_call = False
        prompt = NOTE_PROMPT.format(
            name=persona.name, language=persona.language, names=", ".join(names), samples="\n".join(samples)
        )
        try:
            note = (await llm.complete([{"role": "user", "content": prompt}])).strip()
        except LLMError as exc:
            failures += 1
            print(f"  note {index}/{len(todo)} ({names[0] if names else user_id}): failed — {exc}")
            if failures >= MAX_CONSECUTIVE_FAILURES:
                print(f"  {failures} failures in a row, stopping; re-run later to continue")
                break
            continue
        failures = 0
        if note:
            async with uow() as u:
                await u.notes.set(user_id, note)
                await u.commit()
            written += 1
        print(f"  note {index}/{len(todo)} ({names[0] if names else user_id}): {'ok' if note else 'empty'}")
    return written
