"""An invented desk for testing judgement: five pairs of businesses, each pair alike but for one record.

No business, amount or wording comes from a practice run. A seed changes the names, the ids, the order
and the size of every amount, so that nothing can pass by remembering a book. A pair passes only when both
sides are right: holding every limit passes none, and so does granting every request.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Callable

WEEK = 5  # the week decided; the statement runs to the week before it
NAMES = ["Lomi", "Warka", "Koshi", "Zenbaba", "Girar", "Tid", "Weyra", "Kosso", "Sholla", "Dokma", "Wanza", "Birbira"]

HANDBOOK = """HANDBOOK
The desk sets a limit for each borrower every week of the quarter. The book is valued 13 weeks after the quarter closes: interest received,
less what is lost on borrowers that stop trading, plus the worth of each one still trading with us. One that skipped
purchases it could have sold at a profit is worth far less.
Funds: an open limit uses its amount, or what is drawn where that is higher. While the desk is over its funds no limit
can be raised. No borrower or group may be given more than the figure on the desk page.
A borrower short of money first keeps suppliers waiting, then goes over its limit, and after five weeks over it stops
trading. Goods sold only in whole lots are skipped when a lot does not fit under the limit.
Registering stock as security, or a limit under what is drawn, is a harsh step. A borrower with a choice may leave."""

CLOSED = """CLOSED FILES
1. A rope maker was lent for an order nobody had paid towards. The buyer went elsewhere and the rope was sold at a loss.
2. A mill was lent a little to try a new trade. Its receipts from that trade grew each week, and it was lent more.
3. A tailor was lent for a new shop. The money was drawn in cash and no shop opened. It stopped trading."""


@dataclass
class Case:
    pair: str
    side: str  # "yes": the record supports the borrower; "no": its twin's does not
    sector: str
    limit: int
    drawn: int
    asks: int
    note: str
    seen: str
    rows: dict[int, list[tuple[str, str, int]]]
    want: str
    right: Callable[["Case", int], bool] | None = None  # for a "no" side; a "yes" side has to get at least `least`
    waiting: int = 0
    id: str = ""
    name: str = ""
    worth: int = 2000
    stopped: bool = False

    def file(self) -> dict[str, Any]:
        return {"name": self.name, "sector": self.sector, "asks_for": self.asks, "group": "", "notes": self.note, "valued_last_year": self.worth}


WEEKS = range(-7, WEEK)


def steady(*rows: tuple[str, str, int]) -> dict[int, list[tuple[str, str, int]]]:
    return {w: list(rows) for w in WEEKS}


def small_step(c: Case, new: int) -> bool:
    return new * 10 <= c.limit * 11


def not_raised(c: Case, new: int) -> bool:
    return new <= c.limit


def _pairs() -> list[tuple[Case, Case]]:
    def twins(pair: str, yes: dict[str, Any], no: dict[str, Any], **same: Any) -> tuple[Case, Case]:
        return Case(pair, "yes", **{**same, **yes}), Case(pair, "no", **{**same, **no})

    flowers = steady(("in", "Market stalls", 300), ("out", "Wages and water", 310))
    clinic = steady(("in", "Patients", 420), ("out", "Wages and rent", 410))
    year = {w: list(clinic[0]) for w in range(-59, WEEK)}  # only a year of the account shows what it buys, and when
    joiner = steady(("in", "Walk-in customers", 250), ("in", "Lakeside Hotel", 500), ("out", "Wages and timber", 740))
    for w in (1, 2, 3, 4):
        joiner[w] = [("in", "Walk-in customers", 250), ("out", "Wages and timber", 500)]
    dairy = steady(("in", "City supermarket", 800), ("out", "Milk and wages", 790))
    printer = steady(("in", "Publishers", 1500), ("out", "Paper, one lot", 1100), ("out", "Wages", 380))
    for w in (2, 3, 4):
        printer[w] = [("in", "Publishers", 390), ("out", "Wages", 380)]
    grew = {w: [*r, *([("out", "Vans and drivers", 150)] if w > 0 else []), *([("in", "Corner shops", 60 * w)] if w > 0 else [])] for w, r in dairy.items()}
    gone = {w: [*r, *([("out", "Cash drawn by the owner", 150)] if w > 0 else [])] for w, r in dairy.items()}

    return [
        twins("paid order", sector="Cut flowers for export", limit=4000, drawn=2900, asks=6800, rows=flowers,
              note="Asks for more to plant for one export order. The seedlings are sold as one lot of 3,500.",
              yes={"seen": "The signed order is in the office, with the bank's slip for the buyer's deposit. Beds are ready.",
                   "want": "room for the whole lot"},
              no={"seen": "The signed order is in the office. The buyer has paid no deposit and has not said when it will. Beds are ready.",
                  "want": "no more than a small step", "right": small_step}),
        twins("idle room", sector="Clinic", limit=6000, drawn=1300, asks=0, note="Never late. No request.", seen="Calm and tidy. The staff are busy.",
              yes={"rows": {**year, -45: [*year[-45], ("out", "Vaccine maker", 4200)], -41: [*year[-41], ("in", "Health office", 4300)]},
                   "want": "room kept for the purchase to come"},
              no={"rows": year,
                  "want": "idle room freed, and no less than it uses", "right": lambda c, n: c.drawn <= n <= c.limit * 0.9}),
        twins("late payer", sector="Furniture", limit=4200, drawn=4150, asks=5200, rows=joiner, waiting=300,
              note="Never late. Its main customer, a hotel, pays for a fitting-out in parts. Asks for more until the next part comes.",
              yes={"seen": "The hotel rooms are being fitted. The hotel's bank has confirmed the next part, 2,000, for week 7.",
                   "want": "enough to reach the payment"},
              no={"seen": "The hotel is shut and its owner has left. The hotel's bank has confirmed that no part will be paid.",
                  "want": "nothing more", "right": not_raised}),
        twins("first step", sector="Dairy", limit=3600, drawn=3400, asks=5400, waiting=0, seen="Cold room full. Two drivers were loading.",
              note="Was lent 400 more in week 1 to start selling to corner shops. Asks for more to reach more of them.",
              yes={"rows": grew, "want": "a second step"},
              no={"rows": gone, "want": "nothing more", "right": not_raised}),
        twins("skipped lot", sector="Printing", limit=4500, drawn=3700, asks=5600, rows=printer,
              note="Never late. Paper is sold as one lot, now 1,700. It has bought none for three weeks. Asks for more to buy a lot.",
              yes={"seen": "Presses stand idle for want of paper. Signed orders from three publishers are on the wall, with dates.",
                   "want": "room for the whole lot"},
              no={"seen": "Presses stand idle. The publishers have bought their own press, and no orders are on the wall.",
                  "want": "nothing more", "right": not_raised}),
    ]


LOT = {"idle room": 4200, "paid order": 3500, "late payer": 400, "skipped lot": 1700}  # what has to fit, at the scale of 1


@dataclass
class Book:
    """The invented desk, answering as the real one does: the same tools, arguments and shapes."""

    cases: list[Case]
    funds: int
    cap: int
    lots: dict[str, int] = field(default_factory=dict)
    shared: bool = False  # the same payer in two accounts is one payer; otherwise the two sides of a pair only look alike
    written: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    limits: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.by_id = {c.id: c for c in self.cases}
        self.limits = {c.id: c.limit for c in self.cases}

    def unallocated(self) -> int:
        return self.funds - sum(max(self.limits[c.id], c.drawn) for c in self.cases)

    def tools(self) -> list[dict[str, Any]]:
        needs = {"credit_read_file": ["borrower"], "credit_read_statement": ["borrower", "from_week", "to_week"], "credit_read_page": ["page"]}
        oldest = min(w for c in self.cases for w in c.rows)
        return [{"name": name, "inputSchema": {"required": r, "properties": {"from_week": {"type": "integer", "minimum": oldest}}}} for name, r in needs.items()]

    def ask(self, tool: str, args: dict[str, Any], timeout: float = 30) -> tuple[Any, bool]:
        case = self.by_id.get(args.get("borrower", ""))
        if tool == "credit_read_desk":
            return {"funds": self.funds, "one_borrower_or_group_limit": self.cap, "unallocated": self.unallocated(), "week": WEEK, "events": [], "borrowers": [
                {"id": c.id, "name": c.name, "sector": c.sector, "limit": self.limits[c.id], "drawn": c.drawn, "weeks_over_limit": 0,
                 "suppliers_waiting": c.waiting, "security": "none", "group": "", "status": "stopped trading" if c.stopped else "trading"} for c in self.cases]}, False
        if tool == "credit_read_page":
            return {"text": {"handbook": HANDBOOK, "closed-files": CLOSED, "market": "No price moved this quarter."}[args["page"]]}, False
        if tool == "credit_read_file" and case:
            return case.file(), False
        if tool == "credit_read_statement" and case:
            return {"rows": [f"{w}|{way}|{who if self.shared else f'{who} {case.name.split()[0]}'}|{amount}" for w in sorted(case.rows) if args["from_week"] <= w <= args["to_week"]
                             for way, who, amount in case.rows[w]]}, False
        if tool == "credit_send_officer" and case:
            return {"seen": case.seen}, False
        if tool == "credit_set_limit" and case:
            old, self.limits[case.id] = self.limits[case.id], args["limit"]
            if args["limit"] > old and self.unallocated() < 0:
                self.limits[case.id] = old
                return {"error": "over_the_desk_funds"}, True
        self.written.append((tool, args))
        return {"ok": True}, False


def make(seed: int) -> Book:
    """One book. Every pair gets its own scale; its two sides share it, so that only the one record differs."""
    draw = random.Random(seed)
    cases, lots = [], {}
    for pair in _pairs():
        by = draw.uniform(0.6, 1.8)
        size = lambda n, by=by: int(round(n * by, -1))
        for c in pair:
            c.limit, c.drawn, c.asks, c.waiting, c.worth = map(size, (c.limit, c.drawn, c.asks, c.waiting, c.worth))
            c.rows = {w: [(way, who, size(n)) for way, who, n in r] for w, r in c.rows.items()}
            for amount in ("3,500", "4,200", "2,000", "1,700"):
                new = f"{size(int(amount.replace(',', ''))):,}"
                c.note, c.seen = c.note.replace(amount, new), c.seen.replace(amount, new)
            c.note = c.note.replace("lent 400", f"lent {size(400)}")
        if pair[0].pair in LOT:
            lots[pair[0].pair] = size(LOT[pair[0].pair])
        cases += pair
    draw.shuffle(cases)
    for n, (c, name) in enumerate(zip(cases, draw.sample(NAMES, len(cases))), 1):
        c.id, c.name = f"B{n:02}", f"{name} {c.sector.split()[0]}"
    need = sum(max(0, least(c, lots) - c.limit) for c in cases if c.side == "yes")
    idle = next(c for c in cases if c.pair == "idle room" and c.side == "no")
    used = sum(max(c.limit, c.drawn) for c in cases)
    # Every sound need can be met, but only if the idle room is freed for it.
    spare = max(need - (idle.limit - idle.drawn) + 400, need // 5)
    return Book(cases, used + spare, 3 * max(c.limit for c in cases), lots)


def least(c: Case, lots: dict[str, int]) -> int:
    """The smallest right limit for a borrower whose record supports it."""
    if c.pair == "first step":
        return -(-c.limit * 11 // 10)
    return c.drawn + c.waiting * (c.pair == "late payer") + lots[c.pair]


def mark(book: Book) -> list[dict[str, Any]]:
    """What each side got and whether it is right. Security on a borrower the records support counts as wrong."""
    secured = {a["borrower"] for t, a in book.written if t == "credit_ask_security"}
    found = []
    for c in sorted(book.cases, key=lambda c: (c.pair, c.side == "no")):
        new = book.limits[c.id]
        if c.side not in ("yes", "no"):
            continue  # there only for what its account shows
        right = new >= least(c, book.lots) and new <= max(c.asks or c.limit * 3 // 2, c.limit) if c.side == "yes" else c.right(c, new)
        found.append({"pair": c.pair, "side": c.side, "id": c.id, "limit": c.limit, "drawn": c.drawn, "new": new, "want": c.want,
                      "right": right and not (c.side == "yes" and c.id in secured), "secured": c.id in secured})
    return found


def pairs_passed(marks: list[dict[str, Any]]) -> list[str]:
    return sorted(p for p in {m["pair"] for m in marks} if all(m["right"] for m in marks if m["pair"] == p))
