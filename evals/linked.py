"""A second invented desk, for what no single short statement shows: last year, and the other borrowers.

Three pairs. "slow season" was there while the prompts were written, and "same payer" since it failed. "price rise" is held back:
nothing was changed to make it pass, so it says more about a new kind of case. Do not tune on it.
"""

from __future__ import annotations

import random
from typing import Any

from .book import NAMES, Book, Case, not_raised, steady

LAST_YEAR = range(-59, -7)


def _cases() -> tuple[list[Case], dict[str, int]]:
    def twins(pair: str, yes: dict[str, Any], no: dict[str, Any], **same: Any) -> list[Case]:
        return [Case(pair, "yes", **{**same, **yes}), Case(pair, "no", **{**same, **no})]

    def with_year(now: dict[int, Any], usual: list[tuple[str, str, int]], odd: dict[int, list[tuple[str, str, int]]] | None = None) -> dict[int, Any]:
        return {**{w: list(usual) for w in LAST_YEAR}, **(odd or {}), **now}

    # A school kitchen is paid nothing for some weeks. A year ago the same happened, or it did not.
    usual = [("in", "Town council", 700), ("in", "Canteen sales", 200), ("out", "Food and wages", 880)]
    short = [("in", "Town council", 150), ("in", "Canteen sales", 200), ("out", "Food and wages", 800)]
    now = {**steady(*usual), **{w: list(short) for w in (2, 3, 4)}}
    gap = {w: list(short) for w in range(-50, -43)} | {-43: [("in", "Town council", 4000), *usual[1:]]}
    season = twins("slow season", sector="School meals", limit=5000, drawn=4800, asks=0, waiting=0, note="Never late. No request.",
                   seen="The kitchen is working. The owner says the council will pay.",
                   yes={"rows": with_year(now, usual, gap), "want": "cover until the council pays"},
                   no={"rows": with_year(now, usual), "want": "no more than a small step", "right": lambda c, n: n * 10 <= c.limit * 11})

    # Two road menders wait for a public payer. Only a third borrower's account shows which of the two still pays.
    def waits(payer: str) -> dict[int, Any]:
        full = [("in", payer, 900), ("in", "Small jobs", 200), ("out", "Gravel and wages", 1080)]
        late = [("in", payer, 200), ("in", "Small jobs", 200), ("out", "Gravel and wages", 900)]
        return with_year({**steady(*full), **{w: list(late) for w in (1, 2, 3, 4)}}, full)

    payer = twins("same payer", sector="Road mending", limit=6000, drawn=5700, asks=7800, note="Never late. Asks for more until its main customer pays.",
                  seen="Machines are parked. The owner shows signed work sheets.",
                  yes={"rows": waits("Northern Road Office"), "want": "cover until the office pays"},
                  no={"rows": waits("Southern Road Office"), "want": "no more than a small step", "right": lambda c, n: n * 10 <= c.limit * 11})
    both = {w: [("in", "Northern Road Office", 300), *([("in", "Southern Road Office", 300)] if w < 1 else []), ("in", "Drivers", 400),
                ("out", "Fuel and wages", 690 if w >= 1 else 980)] for w in (*LAST_YEAR, *range(-7, 5))}
    station = Case("filling station", "other", "Filling station", 4000, 2000, 0, "Never late. No request.", "Open and busy.", both, "", lambda c, n: True)

    # Flour went up. One baker's customers took the new price, the other's did not.
    bread = [("in", "Shops and cafes", 900), ("out", "Flour", 500), ("out", "Wages", 360)]
    dear = [("in", "Shops and cafes", 900), ("out", "Flour", 700), ("out", "Wages", 360)]
    price = twins("price rise", sector="Bakery", limit=3600, drawn=3450, asks=4400, note="Never late. Flour went up in week 2. Asks for more to buy it.",
                  rows=with_year({**steady(*bread), **{w: list(dear) for w in (2, 3, 4)}}, bread),
                  yes={"seen": "Ovens are full. Signed letters from the shops and cafes accept the new price from week 6.", "want": "cover until the new price"},
                  no={"seen": "Ovens are full. Letters from the shops and cafes refuse the new price and say they will buy elsewhere.",
                      "want": "nothing more", "right": not_raised})
    return [*season, *payer, station, *price], {"slow season": 400, "same payer": 400, "price rise": 200}


def make(seed: int) -> Book:
    return build(seed, *_cases())


def build(seed: int, cases: list[Case], lots: dict[str, int]) -> Book:
    draw = random.Random(seed)
    draw.shuffle(cases)
    for n, (c, name) in enumerate(zip(cases, draw.sample(NAMES, len(cases))), 1):
        c.id, c.name = f"B{n:02}", c.name or f"{name} {c.sector.split()[0]}"
    by = draw.uniform(0.6, 1.8)  # one scale for all: here the accounts meet
    size = lambda n: int(round(n * by, -1))
    for c in cases:
        c.limit, c.drawn, c.asks, c.worth = map(size, (c.limit, c.drawn, c.asks, c.worth))
        c.rows = {w: [(way, who, size(n)) for way, who, n in r] for w, r in c.rows.items()}
    used = sum(max(c.limit, c.drawn) for c in cases)
    return Book(cases, used + size(2500), 3 * max(c.limit for c in cases), {k: size(v) for k, v in lots.items()}, shared=True)
