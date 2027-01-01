"""The first invented desk, opened over its funds: no limit can be raised before room is freed, and there is just enough of it."""

from __future__ import annotations

from .book import Book, least, make as roomy


def make(seed: int) -> Book:
    while True:
        book = roomy(seed)
        need = sum(max(0, least(c, book.lots) - c.limit) for c in book.cases if c.side == "yes")
        # Room that nothing will use: an idle borrower's, and that of purchases nobody has committed to pay for.
        idle = sum(max(0, c.limit - c.drawn * 11 // 10) for c in book.cases if c.side == "no")
        used = sum(max(c.limit, c.drawn) for c in book.cases)
        over = idle - need * 6 // 5
        if over > used // 100:
            book.funds = used - over
            return book
        seed += 1_000  # these sizes leave no way to pass
