"""python -m desk.worker: work the ticks that the front door has stored, one at a time.

The week number is the one the tick names, or else the tick's place among its run's events. Without a model key or budget the desk is read and saved, and every limit is set again as it stands.
"""

from __future__ import annotations

import hashlib
import logging
import re
import signal
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any, Callable

from . import llm, wire
from .actor import Actor
from .door.__main__ import LOCAL
from .door.store import Store
from .door.tools import RECEIVED
from .mcp import DeskClient, McpClient, McpError, Refused
from .memory import Memory, lessons
from .reader import Desk, Reader
from .week import Shapes, run_week

logger = logging.getLogger("desk.worker")
ROOT = Path(__file__).resolve().parents[1]
TRIES, WAIT_S = 10, 20.0  # the books are ready a few virtual minutes after the desk opens


class NoModel:
    def complete(self, **_: Any) -> llm.Answer:
        raise llm.SpendLimit("no model key")


def connect_desk(world: dict[str, Any]) -> McpClient:
    return DeskClient(world["mcp_url"], world.get("app_token") or world.get("operator_token"))


def folder(local: Path, run: str) -> Path:
    """A name from outside becomes a safe folder name, and two names never share one."""
    return local / "runs" / f"{re.sub(r'[^A-Za-z0-9-]+', '-', run)[:40]}-{hashlib.sha256(run.encode()).hexdigest()[:8]}"


def week_of(tick: dict[str, Any]) -> int | None:
    """The week the tick names. Without one, the caller counts ticks."""
    week = (tick.get("payload") or {}).get("week")
    return week if type(week) is int and week > 0 else None


def clock(messages: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    """When this week began, and how many real seconds it lasts. A week closes at midnight of the run's own time (handbook), on the day its
    note names or else the same day. How fast that time runs is the middle one of what was measured between its weeks, and a message
    that came late is put back to when it was due. What is not known is None."""
    try:
        at = [(datetime.fromisoformat(m["virtual_now"]), float(m[RECEIVED])) for m in messages]
        now, came = at[-1]
        weeks = at[1:] if len(at) > 2 else at  # the start of the session and the first week are only a second apart
        pace = median((b - a).total_seconds() / (t - s) for (a, s), (b, t) in zip(weeks, weeks[1:]) if t > s and b > a)
        due = min(t + (now - v).total_seconds() / pace for v, t in at[-4:])
        named = re.search(r"virtual day (\d+)", str((messages[-1].get("payload") or {}).get("note")))
        day = at[0][0].date() + timedelta(days=int(named[1])) if named else now.date() + timedelta(days=1)
        lasts = (datetime.combine(day, datetime.min.time(), now.tzinfo) - now).total_seconds() / pace
        if len(at) == 2:  # measured over a second only
            due, lasts = came, lasts * 0.75
        return time.monotonic() - (time.time() - min(due, came)), lasts if 30 <= lasts <= 3600 else None
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError, IndexError):
        return None, None


class Worker:
    def __init__(self, store: Store, model: llm.Model, local: Path = LOCAL, connect: Callable[[dict[str, Any]], Desk] = connect_desk,
                 shapes: Shapes = Shapes(), wait_s: float = WAIT_S):
        self.store, self.model, self.local, self.connect, self.shapes, self.wait_s = store, model, local, connect, shapes, wait_s
        self.stopping = threading.Event()
        self._tries: dict[int, int] = {}

    def step(self) -> bool:
        """Work one tick. False when there is none."""
        tick = self.store.next_tick()
        if not tick:
            return False
        run, seq = tick["session"], tick["seq"]
        wire.log("week_start", run=run, tick=tick)
        try:
            worked = self._week(run, week_of(tick) or self.store.ordinal(run, seq), clock(self.store.messages(run, seq)))
        except Refused as e:
            logger.error("the desk refused our token (%s); waiting for a new session", e)
            worked = False
        except McpError as e:
            logger.warning("tick %s: %s", seq, e)
            worked = False
        except Exception:
            logger.exception("tick %s failed", seq)
            worked = False
        wire.log("week_end", run=run, seq=seq, worked=worked)
        tries = self._tries[seq] = self._tries.get(seq, 0) + 1
        if worked or tries >= TRIES:
            if not worked:
                logger.error("tick %s given up after %s tries; limits stay as they are", seq, tries)
            self.store.done(seq)
        else:
            self.stopping.wait(self.wait_s)
        return True

    def _week(self, run: str, number: int, clock: tuple[float | None, float | None] = (None, None)) -> bool:
        session, _ = self.store.session(run)
        client = self.connect(session["world"])
        memory = Memory(folder(self.local, run) / "run.sqlite")
        reader = Reader(client, memory)

        def current_limit(borrower: str) -> int | None:
            body, ok = reader.call(number, "credit_read_desk")
            desk = self.shapes.figures(body) if ok else None
            return desk.borrowers[borrower].limit if desk and borrower in desk.borrowers else None

        actor = Actor(client, memory, lambda: self.store.session(run)[1], current_limit)
        logger.info("run %s week %s", run, number)
        return run_week(number, reader, actor, memory, self.model, self.shapes, lessons=lessons(ROOT / "lessons.md"), clock=clock)

    def run(self) -> None:
        while not self.stopping.is_set():
            if not self.step():
                self.stopping.wait(1.0)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        model: llm.Model = llm.connect(live=True)
    except llm.NoKey as e:
        logger.warning("%s: no agent will run, and every limit stays as it is", e)
        model = NoModel()
    wire.start(LOCAL / "events.jsonl")
    worker = Worker(Store(LOCAL / "front-door.sqlite"), model)
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: worker.stopping.set())
    worker.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
