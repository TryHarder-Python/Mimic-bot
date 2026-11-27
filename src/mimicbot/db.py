import sqlite3
import threading
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from mimicbot.models import ChatMessage, CorpusEntry

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    chat_id    INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    user_id    INTEGER,
    name       TEXT NOT NULL,
    username   TEXT,
    text       TEXT NOT NULL,
    reply_to   INTEGER,
    date       INTEGER NOT NULL,
    is_bot     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (chat_id, message_id)
);
CREATE TABLE IF NOT EXISTS users (
    user_id   INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    username  TEXT,
    last_seen INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS people_notes (
    user_id    INTEGER PRIMARY KEY,
    note       TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS persona_corpus (
    source  TEXT NOT NULL,
    msg_id  INTEGER NOT NULL,
    context TEXT NOT NULL,
    reply   TEXT NOT NULL,
    vector  BLOB,
    PRIMARY KEY (source, msg_id)
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_MESSAGE_COLUMNS = "message_id, user_id, name, username, text, reply_to, date, is_bot"


def _ts(dt: datetime) -> int:
    return int(dt.timestamp())


def _row_to_message(row: tuple) -> ChatMessage:
    message_id, user_id, name, username, text, reply_to, date, is_bot = row
    return ChatMessage(
        message_id=message_id,
        user_id=user_id,
        name=name,
        username=username,
        text=text,
        reply_to=reply_to,
        date=datetime.fromtimestamp(date, UTC),
        is_bot=bool(is_bot),
    )


class Database:
    """All SQLite access. One connection, guarded by a lock so the bot's event loop
    and worker threads (embeddings) can share it."""

    def __init__(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.RLock()
        with self._lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    # --- messages -------------------------------------------------------------

    def add_message(self, chat_id: int, msg: ChatMessage) -> None:
        self.add_messages(chat_id, [msg])

    def add_messages(self, chat_id: int, msgs: Iterable[ChatMessage]) -> None:
        rows = [
            (chat_id, m.message_id, m.user_id, m.name, m.username, m.text, m.reply_to,
             _ts(m.date), int(m.is_bot))
            for m in msgs
        ]
        with self._lock, self.conn:
            self.conn.executemany(
                f"INSERT OR REPLACE INTO messages (chat_id, {_MESSAGE_COLUMNS}) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )

    def recent_messages(self, chat_id: int, limit: int) -> list[ChatMessage]:
        """The last `limit` messages, oldest first."""
        with self._lock:
            rows = self.conn.execute(
                f"SELECT {_MESSAGE_COLUMNS} FROM messages WHERE chat_id = ? "
                "ORDER BY message_id DESC LIMIT ?",
                (chat_id, limit),
            ).fetchall()
        return [_row_to_message(r) for r in reversed(rows)]

    def get_message(self, chat_id: int, message_id: int) -> ChatMessage | None:
        with self._lock:
            row = self.conn.execute(
                f"SELECT {_MESSAGE_COLUMNS} FROM messages WHERE chat_id = ? AND message_id = ?",
                (chat_id, message_id),
            ).fetchone()
        return _row_to_message(row) if row else None

    def count_messages(self, chat_id: int) -> int:
        with self._lock:
            return self.conn.execute(
                "SELECT COUNT(*) FROM messages WHERE chat_id = ?", (chat_id,)
            ).fetchone()[0]

    # --- users and notes ------------------------------------------------------

    def upsert_user(self, user_id: int, name: str, username: str | None, seen_at: datetime) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO users (user_id, name, username, last_seen) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET name = excluded.name, "
                "username = excluded.username, last_seen = excluded.last_seen",
                (user_id, name, username, _ts(seen_at)),
            )

    def get_note(self, user_id: int) -> str | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT note FROM people_notes WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row[0] if row else None

    def set_note(self, user_id: int, note: str) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO people_notes (user_id, note, updated_at) VALUES (?, ?, ?)",
                (user_id, note, _ts(datetime.now(UTC))),
            )

    def notes_for(self, user_ids: Sequence[int]) -> dict[int, str]:
        if not user_ids:
            return {}
        marks = ", ".join("?" for _ in user_ids)
        with self._lock:
            rows = self.conn.execute(
                f"SELECT user_id, note FROM people_notes WHERE user_id IN ({marks})",
                list(user_ids),
            ).fetchall()
        return dict(rows)

    # --- Ostap corpus ----------------------------------------------------------

    def add_corpus_entries(self, entries: Iterable[CorpusEntry]) -> int:
        """Insert new entries, skip ones already stored. Returns how many were new."""
        rows = [(e.source, e.msg_id, e.context, e.reply) for e in entries]
        with self._lock, self.conn:
            cur = self.conn.executemany(
                "INSERT OR IGNORE INTO persona_corpus (source, msg_id, context, reply) "
                "VALUES (?, ?, ?, ?)",
                rows,
            )
            return max(cur.rowcount, 0)

    def corpus_without_vectors(self) -> list[CorpusEntry]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT source, msg_id, context, reply FROM persona_corpus "
                "WHERE vector IS NULL ORDER BY source, msg_id"
            ).fetchall()
        return [CorpusEntry(*r) for r in rows]

    def set_corpus_vectors(self, keys: Sequence[tuple[str, int]], vectors: np.ndarray) -> None:
        vectors = np.asarray(vectors, dtype=np.float32)
        rows = [(vec.tobytes(), source, msg_id) for (source, msg_id), vec in zip(keys, vectors, strict=True)]
        with self._lock, self.conn:
            self.conn.executemany(
                "UPDATE persona_corpus SET vector = ? WHERE source = ? AND msg_id = ?", rows
            )

    def corpus_with_vectors(self) -> tuple[list[CorpusEntry], np.ndarray]:
        """Entries that have a vector, and the matching `(n, dim)` float32 matrix."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT source, msg_id, context, reply, vector FROM persona_corpus "
                "WHERE vector IS NOT NULL ORDER BY source, msg_id"
            ).fetchall()
        if not rows:
            return [], np.zeros((0, 0), dtype=np.float32)
        entries = [CorpusEntry(*r[:4]) for r in rows]
        matrix = np.stack([np.frombuffer(r[4], dtype=np.float32) for r in rows])
        return entries, matrix

    # --- settings and counters -----------------------------------------------

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self._lock:
            row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value)
            )

    def increment_counter(self, key: str) -> int:
        """Atomically add 1 to an integer setting (missing = 0) and return the new value."""
        with self._lock, self.conn:
            row = self.conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, '1') "
                "ON CONFLICT(key) DO UPDATE SET value = CAST(value AS INTEGER) + 1 "
                "RETURNING value",
                (key,),
            ).fetchone()
        return int(row[0])
