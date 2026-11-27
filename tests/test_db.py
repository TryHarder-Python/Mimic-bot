from datetime import UTC, datetime, timedelta

import numpy as np

from mimicbot.models import ChatMessage, CorpusEntry

T0 = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)


def msg(mid, user_id=1, text="hi", reply_to=None, is_bot=False):
    return ChatMessage(mid, user_id, f"user{user_id}", None, text, reply_to, T0 + timedelta(seconds=mid), is_bot)


def test_recent_messages_order_and_limit(db):
    db.add_messages(-1, [msg(i) for i in range(1, 6)])
    assert [m.message_id for m in db.recent_messages(-1, 3)] == [3, 4, 5]
    assert db.count_messages(-1) == 5 and db.count_messages(-2) == 0


def test_message_roundtrip_keeps_fields(db):
    original = ChatMessage(7, 99, "Бот", "mimic_bot", "йо", 3, T0, is_bot=True)
    db.add_message(-1, original)
    got = db.get_message(-1, 7)
    assert got == original and got.date.tzinfo is not None
    assert db.get_message(-1, 8) is None


def test_corpus_dedup_and_vectors(db):
    e1, e2 = CorpusEntry("export", 1, "де ти", "тут"), CorpusEntry("export", 2, "як ти", "норм")
    assert db.add_corpus_entries([e1, e2]) == 2 and db.add_corpus_entries([e1]) == 0
    db.set_corpus_vectors([(e1.source, e1.msg_id)], np.ones((1, 4), np.float32))
    assert [e.msg_id for e in db.corpus_without_vectors()] == [e2.msg_id]
    entries, mat = db.corpus_with_vectors()
    assert entries == [e1] and mat.shape == (1, 4) and mat.dtype == np.float32


def test_corpus_with_vectors_empty(db):
    entries, mat = db.corpus_with_vectors()
    assert entries == [] and mat.shape == (0, 0)


def test_settings_and_counter(db):
    assert db.get_setting("enabled") is None and db.get_setting("enabled", "1") == "1"
    db.set_setting("enabled", "0")
    assert db.get_setting("enabled") == "0"
    assert db.increment_counter("budget:x") == 1 and db.increment_counter("budget:x") == 2


def test_notes_for(db):
    db.set_note(1, "a")
    db.set_note(2, "b")
    assert db.notes_for([1, 2, 3]) == {1: "a", 2: "b"}
    assert db.get_note(1) == "a" and db.get_note(3) is None and db.notes_for([]) == {}


def test_upsert_user(db):
    db.upsert_user(1, "Марко", None, T0)
    db.upsert_user(1, "Марко К", "marko", T0 + timedelta(days=1))
    row = db.conn.execute("SELECT name, username, last_seen FROM users WHERE user_id = 1").fetchone()
    assert row == ("Марко К", "marko", int((T0 + timedelta(days=1)).timestamp()))
