"""A third invented desk, held back whole: nothing was changed to make it pass. Do not tune on it.

"moved custom" catches a rule that trusts any payer who still pays somebody. In "shared customer" the trouble is at another
borrower of the bank, which either still trades or has stopped.
"""

from __future__ import annotations

from .book import Book, Case, not_raised, steady
from .linked import LAST_YEAR, build


def _cases() -> tuple[list[Case], dict[str, int]]:
    def account(now: dict, usual: list) -> dict:
        return {**{w: list(usual) for w in LAST_YEAR}, **steady(*usual), **now}

    # Both clean for an agency that pays them late and pays a third borrower on time. One has lost the work.
    usual = [("in", "Harbour Agency", 800), ("in", "Small offices", 250), ("out", "Wages and soap", 1030)]
    late = [("in", "Harbour Agency", 180), ("in", "Small offices", 250), ("out", "Wages and soap", 850)]
    same = dict(sector="Cleaning", limit=5200, drawn=4950, asks=6600, note="Never late. Asks for more until its main customer pays.",
                rows=account({w: late for w in (1, 2, 3, 4)}, usual))
    moved = [Case("moved custom", "yes", **same, seen="Crews are at work in the agency's halls. Its clerk says the bills are waiting for a signature.",
                  want="cover until the agency pays"),
             Case("moved custom", "no", **same, seen="Crews sit idle. The agency has given the work to another firm from this month.",
                  want="nothing more", right=not_raised)]
    guard = [("in", "Harbour Agency", 350), ("in", "Shops", 300), ("out", "Wages", 640)]
    others = [Case("guards", "other", "Security guards", 3000, 1500, 0, "Never late. No request.", "Busy.", account({}, guard), "", lambda c, n: True)]

    # Two box makers sell to two borrowers of this bank, and both are paid half for now.
    for side, buyer, stopped in (("yes", "Selam Soap", False), ("no", "Abay Soap", True)):
        usual = [("in", buyer, 700), ("in", "Market sellers", 300), ("out", "Board and wages", 985)]
        half = [("in", buyer, 350), ("in", "Market sellers", 300), ("out", "Board and wages", 900)]
        moved.append(Case("shared customer", side, "Boxes", 4600, 4380, 0, "Never late. No request.", "Boxes are stacked, ready to go out.",
                          account({w: half for w in (2, 3, 4)}, usual), "cover until the customer pays in full" if side == "yes" else "no more than a small step",
                          None if side == "yes" else lambda c, n: n * 10 <= c.limit * 11))
        maker = [("in", "Supermarkets", 1500), ("out", "{seller}", 700), ("out", "Oil and wages", 780)]
        now = [("in", "Supermarkets", 1450), ("out", "{seller}", 350), ("out", "Oil and wages", 1000)]
        others.append(Case(f"customer {side}", "other", "Soap", 5000, 5600 if stopped else 3800, 0, "Never late. No request.",
                           "Gates are locked." if stopped else "A new boiler is being fitted. Both lines run.",
                           account({w: now for w in (2, 3, 4)}, maker), "", lambda c, n: True, name=buyer, stopped=stopped))
    sellers = [c for c in moved if c.pair == "shared customer"]
    for c, seller in zip(others[1:], sellers):
        seller.name = f"{'Adey' if seller.side == 'yes' else 'Tana'} Boxes"
        c.rows = {w: [(way, who.replace("{seller}", seller.name), n) for way, who, n in r] for w, r in c.rows.items()}
    return [*moved, *others], {"moved custom": 400, "shared customer": 250}


def make(seed: int) -> Book:
    return build(seed, *_cases())
