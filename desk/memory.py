"""What one run remembers, in one SQLite file.

The journal holds every call to the desk with its answer. A borrower record holds what was last judged
about one business; a week's context carries the record, never the journal. Lessons that hold across
quarters are in lessons.md and are written by a person.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS journal (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, week INTEGER NOT NULL, tool TEXT NOT NULL,
  args TEXT NOT NULL, body TEXT NOT NULL, ok INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS records (
  borrower TEXT NOT NULL, week INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY (borrower, week))
"""


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


class Memory:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self.open()) as db:
            db.executescript(_SCHEMA)

    def open(self) -> sqlite3.Connection:
        """In autocommit: each statement is saved as soon as it has run."""
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        return db

    def note(self, week: int, tool: str, args: dict[str, Any], body: Any, ok: bool = True) -> None:
        with closing(self.open()) as db:
            db.execute("INSERT INTO journal (week, tool, args, body, ok) VALUES (?,?,?,?,?)",
                       (week, tool, canonical(args), json.dumps(body), ok))

    def journal(self, week: int | None = None) -> list[dict[str, Any]]:
        with closing(self.open()) as db:
            rows = db.execute("SELECT * FROM journal WHERE ? IS NULL OR week = ? ORDER BY seq", (week, week)).fetchall()
        return [{**dict(r), "args": json.loads(r["args"]), "body": json.loads(r["body"]), "ok": bool(r["ok"])} for r in rows]

    def keep(self, borrower: str, week: int, record: dict[str, Any]) -> None:
        with closing(self.open()) as db:
            db.execute("INSERT OR REPLACE INTO records (borrower, week, body) VALUES (?,?,?)", (borrower, week, json.dumps(record)))

    def record(self, borrower: str, before: int | None = None) -> dict[str, Any] | None:
        """The latest record of one borrower, or the latest from before a week."""
        with closing(self.open()) as db:
            row = db.execute("SELECT week, body FROM records WHERE borrower = ? AND (? IS NULL OR week < ?) ORDER BY week DESC LIMIT 1",
                             (borrower, before, before)).fetchone()
        return {"week": row["week"], **json.loads(row["body"])} if row else None


def lessons(path: Path) -> str:
    return path.read_text().strip() if path.exists() else ""
