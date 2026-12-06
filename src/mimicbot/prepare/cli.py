"""`mimicbot-prepare`: one-time offline preparation, run on the host. Safe to re-run:
corpus entries are de-duplicated, existing vectors, profile and notes are kept."""

import argparse
import asyncio
import logging
import shutil
import sys
from collections import deque
from collections.abc import Iterable, Iterator
from functools import partial
from pathlib import Path

from mimicbot.config import ConfigError, Settings
from mimicbot.db.engine import build_engine, build_session_factory
from mimicbot.db.migrate import upgrade_to_head
from mimicbot.db.unit_of_work import UnitOfWorkFactory
from mimicbot.db.unit_of_work.sqlalchemy import SqlAlchemyUnitOfWork
from mimicbot.dto import ChatMessage, Persona
from mimicbot.llm.client import LLMClient, LLMError
from mimicbot.llm.embeddings import FastEmbedder
from mimicbot.prepare.corpus import build_persona_corpus
from mimicbot.prepare.export_parser import iter_export, read_export_chat_id
from mimicbot.prepare.generate import generate_notes, generate_profile
from mimicbot.prepare.people import collect_samples, collect_stats, select_people

EMBED_BATCH = 64
PREPARE_MAX_TOKENS = 8192  # a profile is long, and thinking models spend tokens before answering
PREPARE_TEMPERATURE = 0.4
FACTS_TEMPLATE = Path(__file__).resolve().parents[3] / "data_templates" / "facts.md"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="mimicbot-prepare", description=__doc__)
    p.add_argument("--export", required=True, type=Path, help="Telegram Desktop export (result.json)")
    p.add_argument("--extra-export", type=Path, help="another export with more messages from the persona")
    p.add_argument("--skip-profile", action="store_true", help="don't (re)generate the profile")
    p.add_argument("--skip-notes", action="store_true", help="don't generate people notes")
    p.add_argument("--force", action="store_true", help="regenerate profile and notes, overwrite profile.md")
    p.add_argument("--seed", type=int, default=200, help="how many recent messages to load as history")
    return p.parse_args(argv)


def _tap(messages: Iterable[ChatMessage], sink: deque) -> Iterator[ChatMessage]:
    for msg in messages:
        sink.append(msg)
        yield msg


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        asyncio.run(_run(_parse_args(argv)))
    except ConfigError as exc:
        sys.exit(f"mimicbot-prepare: {exc}")


async def _run(args: argparse.Namespace) -> None:
    settings = Settings()
    settings.require_prepare()  # before anything is created: no persona, nothing to prepare
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    engine = build_engine(settings.database_url)
    try:
        await upgrade_to_head(engine)  # creates the database on the first run
        uow = partial(SqlAlchemyUnitOfWork, build_session_factory(engine))
        await _prepare(args, settings, data_dir, uow)
    finally:
        await engine.dispose()


async def _prepare(
    args: argparse.Namespace,
    settings: Settings,
    data_dir: Path,
    uow: UnitOfWorkFactory,
) -> None:
    """Every step commits on its own, so an interrupted run keeps the finished steps."""
    persona_id = settings.persona_user_id
    persona = settings.persona()
    llm = LLMClient(
        settings.llm_base_url,
        settings.llm_api_key.get_secret_value(),
        settings.llm_model,
        max_tokens=PREPARE_MAX_TOKENS,
        temperature=PREPARE_TEMPERATURE,
        reasoning_effort=settings.llm_reasoning_effort,
    )

    # 1. Corpus of the persona's messages from the main export (+ remember the tail for seeding history)
    print(f"[1/7] Reading {args.export} …")
    tail: deque[ChatMessage] = deque(maxlen=max(args.seed, 0))
    entries = build_persona_corpus(_tap(iter_export(args.export), tail), persona_id, persona.name, "export")
    async with uow() as u:
        added = await u.corpus.add_entries(entries)
        await u.commit()
    print(f"      {len(entries)} messages from {persona.name}, {added} new in the corpus")

    # 2. More of the persona's messages from another export
    if args.extra_export:
        source = args.extra_export.stem
        print(f"[2/7] Reading {args.extra_export} as source '{source}' …")
        extra = build_persona_corpus(iter_export(args.extra_export), persona_id, persona.name, source)
        async with uow() as u:
            added = await u.corpus.add_entries(extra)
            await u.commit()
        print(f"      {len(extra)} messages from {persona.name}, {added} new")
    else:
        print("[2/7] No --extra-export, skipping")

    # 3. Embeddings for entries that don't have one yet (computed with no transaction open)
    async with uow() as u:
        pending = await u.corpus.without_vectors()
    print(f"[3/7] Embedding {len(pending)} corpus entries …")
    if pending:
        embedder = FastEmbedder(settings.embedding_model, data_dir / "models")
        for start in range(0, len(pending), EMBED_BATCH):
            batch = pending[start : start + EMBED_BATCH]
            vectors = embedder.embed([e.context or e.reply for e in batch])
            async with uow() as u:
                await u.corpus.set_vectors([(e.source, e.msg_id) for e in batch], vectors)
                await u.commit()
            print(f"      {min(start + EMBED_BATCH, len(pending))}/{len(pending)}")

    # 4. Profile
    profile_called = await _profile(args, uow, llm, data_dir, persona)

    # 5. People notes
    if args.skip_notes:
        print("[5/7] Skipping people notes (--skip-notes)")
    else:
        if profile_called:
            await asyncio.sleep(60 / settings.prepare_rpm)
        await _notes(args, uow, llm, settings)

    # 6. Seed recent history so the bot has context on first start
    chat_id = read_export_chat_id(args.export)
    async with uow() as u:
        await u.messages.add_many(chat_id, tail)
        await u.commit()
    print(f"[6/7] Seeded {len(tail)} recent messages into chat {chat_id}")

    # 7. Facts template for the owner to fill in
    facts = data_dir / "facts.md"
    if not facts.exists() and FACTS_TEMPLATE.exists():
        shutil.copyfile(FACTS_TEMPLATE, facts)
        print(f"[7/7] Created {facts} — fill in true facts about {persona.name}")
    else:
        print(f"[7/7] {facts} already exists, kept")
    print("Done.")


async def _profile(
    args: argparse.Namespace,
    uow: UnitOfWorkFactory,
    llm: LLMClient,
    data_dir: Path,
    persona: Persona,
) -> bool:
    """Returns True when an LLM request was made."""
    if args.skip_profile:
        print("[4/7] Skipping profile (--skip-profile)")
        return False
    async with uow() as u:
        if await u.state.profile() and not args.force:
            print("[4/7] Profile already generated, kept (use --force to regenerate)")
            return False
        with_vectors, _ = await u.corpus.with_vectors()
        without_vectors = await u.corpus.without_vectors()
    texts = [e.reply for e in [*with_vectors, *without_vectors]]
    print(f"[4/7] Generating {persona.name}'s profile from {len(texts)} messages …")
    try:
        profile = await generate_profile(llm, persona, texts)
    except LLMError as exc:
        print(f"      failed: {exc} — re-run later")
        return True
    if not profile:
        print("      the model returned nothing — re-run later")
        return True
    async with uow() as u:
        await u.state.set_profile(profile)
        await u.commit()
    path = data_dir / "profile.md"
    if not path.exists() or args.force:
        path.write_text(profile + "\n", encoding="utf-8")
        print(f"      written to {path} (edit it freely, it overrides the generated one)")
    else:
        print(f"      {path} exists and was kept (it overrides the generated profile)")
    return True


async def _notes(
    args: argparse.Namespace,
    uow: UnitOfWorkFactory,
    llm: LLMClient,
    settings: Settings,
) -> None:
    persona_id = settings.persona_user_id
    print("[5/7] Collecting member stats …")
    stats = collect_stats(iter_export(args.export), persona_id)
    people = select_people(stats, persona_id)
    async with uow() as u:
        existing = await u.notes.for_users(people)
    todo = {uid for uid in people if args.force or uid not in existing}
    print(f"      {len(people)} people selected, {len(todo)} without a note")
    if not todo:
        return
    samples = collect_samples(iter_export(args.export), todo, persona_id, settings.persona().name)
    batch = [
        (uid, [name for name, _ in stats[uid].names.most_common(5)], samples[uid]) for uid in people if uid in todo
    ]
    minutes = len(batch) / settings.prepare_rpm
    print(f"      generating {len(batch)} notes at {settings.prepare_rpm}/min (~{minutes:.0f} min) …")
    written = await generate_notes(
        llm, uow, batch, rpm=settings.prepare_rpm, persona=settings.persona(), force=args.force
    )
    print(f"      {written} notes written")
