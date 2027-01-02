"""What the front door keeps across a restart: answers, sessions, ticks and stops.

A session is kept as it came, token included, because the desk's tools are called with it.
The file is git-ignored and readable by its owner only.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

_SCHEMA = """
CREATE TABLE IF NOT EXISTS answers (message_id TEXT PRIMARY KEY, output TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY, body TEXT NOT NULL, stopped INTEGER NOT NULL DEFAULT 0, seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL, id TEXT NOT NULL,
  body TEXT NOT NULL, output TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, UNIQUE (session, id))
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
        self.path = path
        with self.transaction() as db:
            for statement in _SCHEMA.split(";"):
                db.execute(statement)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """One write transaction: the answer and what it did are saved together, or neither is."""
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def next_tick(self) -> dict[str, Any] | None:
        """The oldest tick not yet worked, of a run that is not stopped."""
        with self.transaction() as db:
            row = db.execute("SELECT e.seq, e.session, e.body FROM events e JOIN sessions s ON s.id = e.session "
                             "WHERE e.done = 0 AND s.stopped = 0 ORDER BY e.seq LIMIT 1").fetchone()
        return {"seq": row["seq"], "session": row["session"], **json.loads(row["body"])} if row else None

    def done(self, seq: int) -> None:
        with self.transaction() as db:
            db.execute("UPDATE events SET done = 1 WHERE seq = ?", (seq,))

    def ordinal(self, run_id: str, seq: int) -> int:
        """Which of its run's events this one is, counted from 1. The same after a restart."""
        with self.transaction() as db:
            return db.execute("SELECT COUNT(*) FROM events WHERE session = ? AND seq <= ?", (run_id, seq)).fetchone()[0]

    def messages(self, run_id: str, seq: int) -> list[dict[str, Any]]:
        """What the run sent up to this event, the start of the session first."""
        with self.transaction() as db:
            found = db.execute("SELECT body FROM sessions WHERE id = ?", (run_id,)).fetchall()
            found += db.execute("SELECT body FROM events WHERE session = ? AND seq <= ? ORDER BY seq", (run_id, seq)).fetchall()
        return [json.loads(row["body"]) for row in found]

    def session(self, run_id: str) -> tuple[dict[str, Any], bool] | None:
        """What start_session said, and whether the run has been stopped."""
        with self.transaction() as db:
            row = db.execute("SELECT body, stopped FROM sessions WHERE id = ?", (run_id,)).fetchone()
        return (json.loads(row["body"]), bool(row["stopped"])) if row else None


def answer_for(db: sqlite3.Connection, message_id: str) -> dict[str, Any] | None:
    row = db.execute("SELECT output FROM answers WHERE message_id = ?", (message_id,)).fetchone()
    return json.loads(row["output"]) if row else None


def save_answer(db: sqlite3.Connection, message_id: str, output: dict[str, Any]) -> None:
    db.execute("INSERT INTO answers (message_id, output) VALUES (?, ?)", (message_id, json.dumps(output)))
