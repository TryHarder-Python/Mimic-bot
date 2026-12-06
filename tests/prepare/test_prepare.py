import asyncio
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mimicbot.config import Settings
from mimicbot.db.engine import build_engine, build_session_factory
from mimicbot.db.unit_of_work.sqlalchemy import SqlAlchemyUnitOfWork
from mimicbot.dto import ChatMessage, Persona
from mimicbot.llm.client import LLMError
from mimicbot.prepare import cli
from mimicbot.prepare.corpus import build_persona_corpus
from mimicbot.prepare.export_parser import iter_export
from mimicbot.prepare.generate import generate_notes, generate_profile
from mimicbot.prepare.people import PersonStats, collect_samples, collect_stats, select_people
from tests.fakes import FakeEmbedder, FakeLLM

FIXTURE = Path(__file__).parents[1] / "fixtures" / "mini_export.json"
PERSONA = 1000001
SAM = Persona("Sam", "Polish", ("sam",))
USER1_NAME = "Марко"


def test_corpus_uses_replied_message_as_context():
    entries = build_persona_corpus(iter_export(FIXTURE), PERSONA, "Sam", "export")
    assert len(entries) == 3 and entries[0].context.startswith(f"{USER1_NAME}:")
    assert entries[0].reply == "та я йду" and entries[0].source == "export" and entries[0].msg_id == 8
    assert entries[1].context == f"{USER1_NAME}: [photo] дивіться що знайшов"


def test_corpus_without_reply_uses_previous_messages():
    entry = build_persona_corpus(iter_export(FIXTURE), PERSONA, "Sam", "export")[2]
    lines = entry.context.splitlines()
    assert entry.msg_id == 12 and len(lines) <= 3
    assert lines[-1] == f"{USER1_NAME}: остап, ти де взагалі?"
    assert lines[0] == "Sam: ахах топ"  # the persona's own lines are labelled like in the live prompt


def test_corpus_skips_media_only_messages():
    now = datetime.now(UTC)
    msgs = [
        ChatMessage(1, PERSONA, "S", None, "[sticker 😂]", None, now),
        ChatMessage(2, PERSONA, "S", None, "[photo] глянь", None, now),
    ]
    assert [e.msg_id for e in build_persona_corpus(msgs, PERSONA, "Sam", "export")] == [2]


def test_collect_stats_counts_both_directions():
    stats = collect_stats(iter_export(FIXTURE), PERSONA)
    assert stats[1].persona_interactions == 2 and stats[1].count == 3
    assert stats[1].names.most_common(1)[0][0] == USER1_NAME
    assert stats[2].persona_interactions == 0 and None not in stats


def test_select_people_includes_interlocutors_and_top():
    stats = {uid: PersonStats(uid, Counter({f"u{uid}": 1}), 100 + uid, 0) for uid in range(100, 160)}
    stats[5] = PersonStats(5, Counter({"E": 1}), 1, 1)
    stats[PERSONA] = PersonStats(PERSONA, Counter({"S": 1}), 10_000, 0)
    chosen = select_people(stats, PERSONA, top_n=50)
    assert 5 in chosen and PERSONA not in chosen and len(chosen) == 51
    assert 100 not in chosen  # the least active non-interlocutors fall outside the top 50


def test_collect_samples_has_exchanges_and_long_messages():
    samples = collect_samples(iter_export(FIXTURE), {1, 2}, PERSONA, "Sam")
    assert "Sam → Марко: та я йду" in samples[1]
    assert "Марко: остап, ти де взагалі?" in samples[1]
    assert samples[2] == []  # "hi @x" and a sticker are shorter than 15 chars


async def test_generate_profile_sends_all_texts():
    llm = FakeLLM("  # Профіль\n")
    assert await generate_profile(llm, SAM, ["та норм", "ахах"]) == "# Профіль"
    prompt = "\n".join(m["content"] for m in llm.calls[0])
    assert "та норм" in prompt and "ахах" in prompt and "written by Sam" in prompt and "Ostap" not in prompt


async def test_notes_prompt_names_persona_and_language(uow):
    llm = FakeLLM("note")
    await generate_notes(llm, uow, [(1, ["A"], ["x"])], rpm=6000, persona=SAM)
    prompt = llm.calls[0][0]["content"]
    assert "in Polish" in prompt and "with Sam" in prompt and "Ukrainian" not in prompt and "Ostap" not in prompt


async def set_note(uow, user_id, note):
    async with uow() as u:
        await u.notes.set(user_id, note)
        await u.commit()


async def get_note(uow, user_id):
    async with uow() as u:
        return await u.notes.get(user_id)


async def test_generate_notes_resumes_and_survives_errors(uow):  # Review Focus #5
    await set_note(uow, 1, "old")
    llm = FakeLLM(side_effects=[LLMError("429"), "note for 3"])
    n = await generate_notes(llm, uow, [(1, ["A"], ["x"]), (2, ["B"], ["y"]), (3, ["C"], ["z"])], rpm=6000, persona=SAM)
    assert n == 1
    assert [await get_note(uow, uid) for uid in (1, 2, 3)] == ["old", None, "note for 3"]


async def test_generate_notes_force_overwrites(uow):
    await set_note(uow, 1, "old")
    assert await generate_notes(FakeLLM("new"), uow, [(1, ["A"], ["x"])], rpm=6000, persona=SAM, force=True) == 1
    assert await get_note(uow, 1) == "new"


def read_db(url, query):
    """Run `query(uow)` against the database the CLI wrote (the test itself is sync)."""

    async def run():
        engine = build_engine(url)
        try:
            async with SqlAlchemyUnitOfWork(build_session_factory(engine)) as u:
                return await query(u)
        finally:
            await engine.dispose()

    return asyncio.run(run())


async def _corpus_size(u):
    return len((await u.corpus.with_vectors())[0])


async def _summary(u):
    return await _corpus_size(u), await u.state.profile(), await u.notes.get(1), await u.messages.count(-10042)


def test_cli_end_to_end_with_fakes(tmp_path, monkeypatch):
    url = f"sqlite+aiosqlite:///{tmp_path / 'mimicbot.db'}"
    monkeypatch.chdir(tmp_path)  # any relative default (data/…) lands in tmp, never in the repo
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("PREPARE_RPM", "60000")
    monkeypatch.setenv("PERSONA_USER_ID", str(PERSONA))
    monkeypatch.setenv("PERSONA_NAME", "Sam")
    monkeypatch.setattr(cli, "FastEmbedder", FakeEmbedder)
    llms = []

    def fake_llm(*args, **kwargs):
        llms.append(FakeLLM("text"))
        return llms[-1]

    monkeypatch.setattr(cli, "LLMClient", fake_llm)

    cli.main(["--export", str(FIXTURE)])
    corpus, profile, note, stored = read_db(url, _summary)
    assert corpus == 3 and profile == "text" and note == "text" and stored > 0
    assert (tmp_path / "profile.md").exists() and (tmp_path / "facts.md").exists()
    first_run_calls = len(llms[0].calls)
    assert first_run_calls >= 2  # profile + at least one note

    cli.main(["--export", str(FIXTURE)])  # idempotent re-run
    assert read_db(url, _corpus_size) == 3
    assert llms[1].calls == []  # profile and notes already exist → no LLM requests


def test_prepare_without_persona_stops(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "Settings", lambda: Settings(_env_file=None, data_dir=tmp_path / "data"))
    with pytest.raises(SystemExit, match="PERSONA_USER_ID, PERSONA_NAME"):
        cli.main(["--export", str(FIXTURE), "--skip-profile", "--skip-notes"])
    assert not (tmp_path / "data").exists()  # stopped before touching anything
