"""The only code that changes the desk. Each write has one key: week, tool and borrower.

The intention is saved before the call. After a crash or a lost answer nobody knows whether the call
ran: a limit is then checked against the desk, a visit or a security request is not sent again, and an
outlook, which only states a value, is.
"""

from __future__ import annotations

import json
from contextlib import closing
from typing import Any, Callable

from .mcp import McpError
from .memory import Memory, canonical
from .reader import Desk

LIMIT, SECURITY, VISIT, OUTLOOK = "credit_set_limit", "credit_ask_security", "credit_send_officer", "credit_file_outlook"
WRITES = (LIMIT, SECURITY, VISIT, OUTLOOK)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS writes (
  week INTEGER NOT NULL, tool TEXT NOT NULL, borrower TEXT NOT NULL,
  args TEXT NOT NULL, state TEXT NOT NULL, body TEXT, PRIMARY KEY (week, tool, borrower))
"""


class Actor:
    def __init__(self, desk: Desk, memory: Memory, stopped: Callable[[], bool], current_limit: Callable[[str], int | None]):
        self.desk, self.memory, self.stopped, self.current_limit = desk, memory, stopped, current_limit
        with closing(memory.open()) as db:
            db.execute(_SCHEMA)

    def write(self, week: int, tool: str, args: dict[str, Any], borrower: str = "") -> str:
        """done, refused (by the desk), unsure (nobody knows whether it ran) or stopped."""
        if tool not in WRITES:
            raise ValueError(f"{tool} is not a write the desk allows us")
        key = (week, tool, borrower)
        with closing(self.memory.open()) as db:
            row = db.execute("SELECT args, state FROM writes WHERE week = ? AND tool = ? AND borrower = ?", key).fetchone()
        if row and row["state"] != "sent":
            return row["state"]
        if self.stopped():
            return "stopped"
        if row:
            args = json.loads(row["args"])  # what was sent the first time, not a later idea
            if tool == LIMIT and self.current_limit(borrower) == args["limit"]:
                return self._save(key, args, "done")
            if tool in (SECURITY, VISIT):
                return self._save(key, args, "unsure")
        self._save(key, args, "sent")
        try:
            body, wrong = self.desk.ask(tool, args)
        except McpError as e:
            self.memory.note(week, tool, args, str(e), False)
            return "unsure"
        self.memory.note(week, tool, args, body, not wrong)
        return self._save(key, args, "refused" if wrong else "done", body)

    def made(self, week: int, tool: str) -> dict[str, Any]:
        """Borrowers for whom this write was tried in a week, with what the desk answered."""
        with closing(self.memory.open()) as db:
            rows = db.execute("SELECT borrower, body FROM writes WHERE week = ? AND tool = ?", (week, tool)).fetchall()
        return {r["borrower"]: json.loads(r["body"] or "null") for r in rows}

    def visits(self, week: int) -> dict[str, Any]:
        """What the officer last saw at each borrower, up to and including this week."""
        with closing(self.memory.open()) as db:
            rows = db.execute("SELECT borrower, week, body FROM writes WHERE tool = ? AND state = 'done' AND week <= ? ORDER BY week",
                              (VISIT, week)).fetchall()
        return {r["borrower"]: {"week": r["week"], "seen": json.loads(r["body"] or "null")} for r in rows}

    def reports(self, week: int) -> dict[str, list[tuple[int, str]]]:
        """Every visit so far, by borrower, oldest first: the week and what was seen."""
        with closing(self.memory.open()) as db:
            rows = db.execute("SELECT borrower, week, body FROM writes WHERE tool = ? AND state = 'done' AND week <= ? ORDER BY week",
                              (VISIT, week)).fetchall()
        found: dict[str, list[tuple[int, str]]] = {}
        for r in rows:
            found.setdefault(r["borrower"], []).append((r["week"], r["body"] or ""))
        return found

    def _save(self, key: tuple[int, str, str], args: dict[str, Any], state: str, body: Any = None) -> str:
        with closing(self.memory.open()) as db:
            db.execute("INSERT OR REPLACE INTO writes (week, tool, borrower, args, state, body) VALUES (?,?,?,?,?,?)",
                       (*key, canonical(args), state, json.dumps(body)))
        return state

    def decision(self, week: int, tool: str, move: dict[str, Any], outcome: str) -> None:
        """A move the gate allowed, with the reason and the records it rests on, and what became of it."""
        self.memory.note(week, f"decision:{tool}", {"borrower": move["borrower"]}, {**move, "outcome": outcome}, outcome == "done")

    def refusal(self, week: int, tool: str, move: Any, why: str) -> None:
        """A move the gate stopped is kept with the reason: it is the evidence that the check works."""
        self.memory.note(week, f"refused:{tool}", {"move": repr(move)}, why, False)
