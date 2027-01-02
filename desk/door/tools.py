"""The five tools of the operator contract. Each one records and answers; none does the desk's work.

  describe       {} -> contract, contract_version, name, version
  start_session  run_id, brief, goal, world {mcp_url, operator_token, expires_at}, virtual_now -> accepted
  deliver        event_id, kind, payload, virtual_now -> event_id, status
  status         {} -> state: idle | working | stopped
  stop           stop_id, reason, virtual_now -> stopped
"""

from __future__ import annotations

import json
import time
import sqlite3
from typing import Any, Callable

from .. import __version__

Args = dict[str, Any]
RECEIVED = "received_at"  # our own clock, in seconds: with the run's own time it shows how long a week is


def _session(db: sqlite3.Connection, args: Args) -> sqlite3.Row | None:
    """The run the relay item names, or else the newest one."""
    if args.get("run_id"):
        return db.execute("SELECT * FROM sessions WHERE id = ?", (args["run_id"],)).fetchone()
    return db.execute("SELECT * FROM sessions ORDER BY seq DESC LIMIT 1").fetchone()


def describe(db: sqlite3.Connection, args: Args) -> Args:
    return {"contract": "operator", "contract_version": "1", "name": "credit-desk", "version": __version__}


def start_session(db: sqlite3.Connection, args: Args) -> Args:
    # The same run again may bring a new token, so its body is taken over. A stopped run stays stopped.
    db.execute("INSERT INTO sessions (id, body, seq) VALUES (?, ?, (SELECT COALESCE(MAX(seq), 0) + 1 FROM sessions)) "
               "ON CONFLICT (id) DO UPDATE SET body = excluded.body", (args["run_id"], json.dumps(args | {RECEIVED: time.time()})))
    return {"accepted": True}


def deliver(db: sqlite3.Connection, args: Args) -> Args:
    """Record a tick once. The same event again gets the same answer and is not worked again."""
    session = _session(db, args)
    session_id = session["id"] if session else args.get("run_id") or ""
    event_id = args["event_id"]
    seen = db.execute("SELECT output FROM events WHERE session = ? AND id = ?", (session_id, event_id)).fetchone()
    if seen:
        return json.loads(seen["output"])
    output = {"event_id": event_id, "status": "accepted"}
    db.execute("INSERT INTO events (session, id, body, output) VALUES (?, ?, ?, ?)",
               (session_id, event_id, json.dumps(args | {RECEIVED: time.time()}), json.dumps(output)))
    return output


def status(db: sqlite3.Connection, args: Args) -> Args:
    session = _session(db, args)
    if session is None:
        return {"state": "idle"}
    if session["stopped"]:
        return {"state": "stopped"}
    waiting = db.execute("SELECT 1 FROM events WHERE session = ? AND done = 0", (session["id"],)).fetchone()
    return {"state": "working" if waiting else "idle"}


def stop(db: sqlite3.Connection, args: Args) -> Args:
    """Without a run's name every run is stopped: one stop too many can be undone, one too few cannot."""
    named = args.get("run_id")
    db.execute("UPDATE sessions SET stopped = 1 WHERE id = ? OR ? IS NULL", (named, named))
    return {"stopped": True}


TOOLS: dict[str, Callable[[sqlite3.Connection, Args], Args]] = {
    t.__name__: t for t in (describe, start_session, deliver, status, stop)}
