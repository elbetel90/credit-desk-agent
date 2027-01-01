"""python -m evals.run [seed, linked:seed, chain:seed or tight:seed ...]: one week of the real agents on an invented book. It spends test budget and sends nothing."""

from __future__ import annotations

import logging
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from desk import llm
from desk.actor import VISIT, Actor
from desk.memory import Memory, lessons
from desk.reader import Reader
from desk.week import Shapes, run_week

from . import chain, linked, tight
from .book import WEEK, Book, make, mark, pairs_passed


def play(book: Book, model: llm.Model) -> Memory:
    """The officer has already been everywhere, so that a case tests what is made of a record and not who is visited."""
    memory = Memory(Path(tempfile.mkdtemp()) / "run.sqlite")
    actor = Actor(book, memory, lambda: False, book.limits.get)
    for n, case in enumerate(book.cases):
        actor.write(2 + n % 3, VISIT, {"borrower": case.id}, case.id)
    run_week(WEEK, Reader(book, memory), actor, memory, model, Shapes(), lessons=lessons(llm.ROOT / "lessons.md"))
    return memory


def report(which: str, model: llm.Model) -> tuple[int, int, str]:
    kind, _, seed = which.rpartition(":")
    book = {"linked": linked.make, "chain": chain.make, "tight": tight.make}.get(kind, make)(int(seed))
    memory = play(book, model)
    marks = mark(book)
    passed = pairs_passed(marks)
    lines = [f"book {which}: {len(passed)} of {len(marks) // 2} pairs {passed}; {sum(m['right'] for m in marks)} of {len(marks)} sides"]
    for m in marks:
        said = memory.record(m["id"]) or {}
        lines.append(f"  {'ok ' if m['right'] else 'BAD'} {m['pair']:12} {m['side']:3} {m['limit']:5} -> {m['new']:5} (drawn {m['drawn']})"
                     f"{' SECURED' if m['secured'] else ''} | wanted {m['want']} | risk {said.get('chance_of_stopping')} {said.get('cause')}, "
                     f"has to draw {said.get('has_to_draw')}, {said.get('proof')}: {str(said.get('proof_record'))[:90]}")
    for r in memory.journal():
        if r["tool"].startswith(("refused", "corrected")):
            lines.append(f"  {r['tool']} {str(r['args'])[:80]} | {str(r['body'])[:120]}")
    return len(passed), len(marks) // 2, "\n".join(lines)


def main() -> int:
    """Books are played side by side: each waits on the model and not on this computer."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    model = llm.connect(live=False)
    before, seeds = model.spend.total(), sys.argv[1:] or ["1", "linked:1"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = list(pool.map(lambda seed: report(seed, model), seeds))
    print("\n".join(text for _, _, text in found))
    print(f"total: {sum(n for n, _, _ in found)} of {sum(n for _, n, _ in found)} pairs; cost {model.spend.total() - before:.4f} USD, {model.spend.limit - model.spend.total():.4f} left")
    return 0


if __name__ == "__main__":
    sys.exit(main())
