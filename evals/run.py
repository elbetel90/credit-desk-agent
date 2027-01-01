"""python -m evals.run [seed ...]: one week of the real agents on an invented book. It spends test budget and sends nothing."""

from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path

from desk import llm
from desk.actor import VISIT, Actor
from desk.memory import Memory, lessons
from desk.reader import Reader
from desk.week import Shapes, run_week

from .book import WEEK, Book, make, mark, pairs_passed


def play(book: Book, model: llm.Model) -> Memory:
    """The officer has already been everywhere, so that a case tests what is made of a record and not who is visited."""
    memory = Memory(Path(tempfile.mkdtemp()) / "run.sqlite")
    actor = Actor(book, memory, lambda: False, book.limits.get)
    for n, case in enumerate(book.cases):
        actor.write(2 + n % 3, VISIT, {"borrower": case.id}, case.id)
    run_week(WEEK, Reader(book, memory), actor, memory, model, Shapes(), lessons=lessons(llm.ROOT / "lessons.md"))
    return memory


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    model = llm.connect(live=False)
    for seed in map(int, sys.argv[1:] or ["1"]):
        before, book = model.spend.total(), make(seed)
        memory = play(book, model)
        marks = mark(book)
        passed = pairs_passed(marks)
        print(f"book {seed}: {len(passed)} of 5 pairs {passed}; cost {model.spend.total() - before:.4f} USD of {model.spend.limit - before:.4f} left")
        for m in marks:
            said = memory.record(m["id"]) or {}
            print(f"  {'ok ' if m['right'] else 'BAD'} {m['pair']:12} {m['side']:3} {m['limit']:5} -> {m['new']:5} (drawn {m['drawn']})"
                  f"{' SECURED' if m['secured'] else ''} | wanted {m['want']} | risk {said.get('chance_of_stopping')} {said.get('cause')}: {str(said.get('verdict'))[:110]}")
        for r in memory.journal():
            if r["tool"].startswith("refused"):
                print("  stopped by code:", r["args"]["move"][:70], "|", str(r["body"])[:110])
    return 0


if __name__ == "__main__":
    sys.exit(main())
