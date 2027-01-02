"""What kind of trouble an account shows, read from how its money moves.

The bank's closed files tell of a few kinds of trouble that look alike in one week and end differently: a payer that is
late, one that is gone, a customer that leaves little by little, trade that shrinks by itself, sums that only go round,
a season that has yet to pay. Each leaves its own mark on the statement and on the statements of the others. This reads the marks.
Nothing here knows a borrower, a sector or an amount of one book.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from .facts import FADING, YEAR, rows

SPAN = 12  # weeks over which a trend is measured
LOOK = 6  # weeks in which one who pays every second or third week is still seen
CLEAR_TREND, FITS = 0.08, 0.5  # a trend counts when it moved this share of the level, and explains this much of the movement
BUYS_LESS = 0.04  # each week, by a business whose customer leaves: it goes on buying less after the customer has gone
ROUND_TRIP = 0.8  # money in and out with one party, the smaller sum being at least this share of the larger
AHEAD = 8  # weeks before the season in which a buyer's advance counts for it
LATE, WEAK, GONE, UNSEEN = "late", "weak", "gone", "unseen"
# Chance that a payer that broke off pays again. Provisional: from the closed files, checked against the saved practice runs.
RETURNS = {LATE: 0.85, WEAK: 0.45, GONE: 0.1, UNSEEN: 0.45}
SAID = {"timing": 0.15, "lasting": -0.15}  # what the analyst's reading moves it by
PAPERS = {"confirmed": 0.95, "unconfirmed": 0.05}  # what the officer saw of the papers behind the money: signed by the payer, it paid in seven of seven accounts carried to its week; unsigned, never
OVERDUE = 14  # weeks after it broke off
SHOWN_GONE = 0.3  # the chance is multiplied by this when a record outside the account shows that it is over


@dataclass
class Flow:
    """What one party pays or is paid in a week now, and how that changes each week."""
    level: float
    slope: float = 0.0

    def at(self, weeks: int) -> float:
        return max(self.level + self.slope * min(weeks, SPAN), 0.0)  # no trend is trusted for longer than it was measured


@dataclass
class Slowed:
    kind: str
    now: float
    usual: float
    owed: float
    back: float  # chance that it pays again
    last: float = 0.0  # what it sent in the last two weeks
    since: int = 0  # the week in which it broke off


@dataclass
class Signs:
    """One account, party by party."""
    pays: dict[str, Flow] = field(default_factory=dict)
    costs: dict[str, Flow] = field(default_factory=dict)
    slowed: dict[str, Slowed] = field(default_factory=dict)
    leaving: dict[str, tuple[float, float]] = field(default_factory=dict)  # a customer that fades little by little: now, once
    shrinking: dict[str, tuple[float, float]] = field(default_factory=dict)  # other trade that does
    goods: str = ""  # the largest purchase that it can bring down when it sells less
    round_trip: dict[str, float] = field(default_factory=dict)  # the share of the receipts that only goes round
    season: dict[int, float] = field(default_factory=dict)  # week: money out beyond the usual, as a year ago
    lots: dict[int, float] = field(default_factory=dict)  # week: a purchase it makes only when there is room
    sales: dict[int, float] = field(default_factory=dict)  # week: what such a purchase brought a year ago
    whole: set[str] = field(default_factory=set)  # everyday purchases that come in whole lots: skipped when they do not fit
    missed: float = 0.0  # what it did not buy of these last week: its sales are short soon
    advance: bool = False  # the buyer of its season's lots has paid lately: the purchase is as good as sold
    year: bool = False  # a whole year of the account was read, so that what it buys now and then is known

    def told(self) -> list[str]:
        """The marks in words, for the agents."""
        said = [f"{p}: {TELLS[s.kind]} (now {s.now:.0f} a week, before {s.usual:.0f})" for p, s in self.slowed.items()]
        said += [f"{p}: a customer that leaves little by little ({now:.0f} a week, once {was:.0f}). Nothing is late, so nothing will be caught up" for p, (now, was) in self.leaving.items()]
        said += [f"{p}: shrinks a little every month ({now:.0f} a week, once {was:.0f})" for p, (now, was) in self.shrinking.items()]
        if self.advance and self.lots:
            weeks = sorted(self.lots)
            said.append(f"season: it buys lots in weeks {weeks[0]} to {weeks[-1]}, about {max(self.lots.values()):.0f} each a year ago, and the buyer has paid an advance. Each needs room in its week, and none after the last")
        return said + [f"{p}: money in and out with it match, {share:.0%} of all receipts. Without it, see what trade is left" for p, share in self.round_trip.items()]


TELLS = {LATE: "broke off at once and still pays our other borrowers: late, and likely to catch up", WEAK: "broke off at once and pays our other borrowers no more either, but still sends a little: in trouble itself",
         GONE: "pays nothing any more, here or to our other borrowers: likely gone",
         UNSEEN: "broke off at once; no other account here shows whether it still pays"}


def _flows(found: list[tuple[int, str, str, int]]) -> dict[tuple[str, str], dict[int, int]]:
    flows: dict[tuple[str, str], dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for week, way, party, amount in found:
        flows[way, party][week] += amount
    return flows


def _middle(numbers: list[float]) -> float:
    return sorted(numbers)[len(numbers) // 2] if numbers else 0.0


def trend(paid: dict[int, int], first: int, week: int) -> Flow:
    """Level and weekly change over the last weeks. Without a clear trend it is the average of the last ones."""
    span = range(max(first, week - SPAN), week)
    n, values = len(span), [paid.get(w, 0) for w in range(max(first, week - SPAN), week)]
    if not n:
        return Flow(0.0)
    mean, mid = sum(values) / n, (n - 1) / 2
    spread = sum((i - mid) ** 2 for i in range(n))
    slope = sum((i - mid) * v for i, v in enumerate(values)) / spread if spread else 0.0
    wide = sum((v - mean) ** 2 for v in values)
    third = max(n // 3, 1)
    start, middle, end = (sum(part) / len(part) for part in (values[:third], values[third:n - third] or values, values[n - third:]))
    steady = (start - middle) * (middle - end) > 0 and min(abs(start - middle), abs(middle - end)) >= abs(start - end) / 5  # one step is no trend
    if n >= 6 and steady and wide and mean and slope ** 2 * spread / wide >= FITS and abs(slope) * n >= CLEAR_TREND * mean:
        return Flow(max(mean + slope * (n - mid), 0.0), slope)
    return Flow(mean)


def _broke_off(paid: dict[int, int], first: int, week: int) -> int | None:
    """The week in which a payer that had paid its usual sum suddenly paid much less, and has not caught up since."""
    first = max(first, week - 2 * SPAN)
    sums = sorted(paid.get(w, 0) for w in range(first, week - 2))
    usual = _middle(sums[len(sums) // 2:])  # of the better half: the longer a payer is silent, the more its silence would look usual
    if not usual or sum(paid.get(w, 0) for w in range(week - 3, week)) / 3 >= FADING * usual:
        return None
    at = week
    while at > first and paid.get(at - 1, 0) < FADING * usual:
        at -= 1
    before = [paid.get(w, 0) for w in range(max(first, at - 4), at)]
    # One that had been falling for long before was leaving already: it did not break off. Of one seen only since, nothing is known.
    if week - at < 3:
        return None  # a week or two may be missed
    return at if before and min(before) >= FADING * usual and paid.get(at, 0) < 0.5 * sum(before) / len(before) else None


def _came_back(paid: dict[int, int], first: int, week: int) -> float | None:
    """What a payer usually pays that had broken off and pays again: the slow weeks and the lump that caught up say nothing of the next ones."""
    usual = _middle([paid.get(w, 0) for w in range(first, week)])
    span = range(max(first, week - 2 * SPAN), week)
    slow = [w for w in span if paid.get(w, 0) < FADING * usual]
    if not usual or not slow or paid.get(week - 1, 0) < FADING * usual:
        return None
    return usual if any(all(w + k in slow for k in range(3)) for w in slow) and max(paid.get(w, 0) for w in range(max(slow) + 1, week)) > 1.5 * usual else None


def whole_lots(handbook: Any) -> set[str]:
    """Words for the goods that the desk's own handbook says are bought in whole lots."""
    text = handbook.get("text", "") if isinstance(handbook, dict) else str(handbook or "")
    said = [s for s in re.split(r"[.:\n]", text.lower()) if "whole lot" in s]
    return {w for s in said for w in re.findall(r"[a-z]{4,}", s.split("bought")[0])}


def prices(market: Any, week: int) -> tuple[set[str], dict[int, float]]:
    """What the market page prices, and each coming week's price as a part of the present one."""
    listed = market.get("prices") if isinstance(market, dict) else None
    by = {p["week"]: p["index"] for p in listed or [] if isinstance(p, dict) and type(p.get("week")) is int and p.get("index")}
    known = [w for w in by if w <= week]
    if not known:
        return set(), {}
    words = set(re.findall(r"[a-z]{4,}", str(market.get("text", "")).lower().split(",")[0]))
    return words, {w: by[w] / by[max(known)] for w in by if w >= week}


def read(statement: Any, history: Any, week: int, names: set[str] = frozenset(), in_lots: set[str] = frozenset()) -> Signs:
    """`names`: the bank's other borrowers, as statements show them. `in_lots`: see `whole_lots`."""
    found = sorted({r for r in rows(history) + rows(statement) if r[0] < week})
    signs = Signs()
    if not found:
        return signs
    first = found[0][0]
    flows, known = _flows(found), first <= week - YEAR
    signs.year, bought_by = known, set()
    total = sum(n for w, way, _, n in found if way == "in" and w >= week - SPAN) or 1
    for (way, party), paid in flows.items():
        seen = sum(w in paid for w in range(first, week))
        recent = sum(w in paid for w in range(week - SPAN, week))
        since = first if seen >= 0.3 * (week - first) else min(paid)
        if seen < 0.3 * (week - first) and not (recent >= 4 and min(paid) >= week - SPAN):
            # Seen now and then: a season, or a purchase made whole. It is expected where it was a year ago.
            if known:
                for w in range(week, week + 26):
                    if n := paid.get(w - YEAR, 0):
                        (signs.season if way == "out" else signs.sales)[w] = (signs.season if way == "out" else signs.sales).get(w, 0) + n
                        if way == "in" and any(w >= week - AHEAD for w in paid):
                            bought_by.add(party)
            continue
        at = _broke_off(paid, first, week) if way == "in" and party not in names else None
        if at is not None:
            usual = _middle([paid.get(w, 0) for w in range(max(first, at - SPAN), at)])
            lately = range(max(at, week - 4), week)
            now = sum(paid.get(w, 0) for w in lately) / len(lately)
            signs.slowed[party] = Slowed(UNSEEN, now, usual, sum(max(usual - paid.get(w, 0), 0) for w in range(at, week)), RETURNS[UNSEEN], paid.get(week - 1, 0) + paid.get(week - 2, 0), at)
            continue
        flow = trend(paid, since, week)
        if way == "in" and party not in names and (again := _came_back(paid, since, week)):
            flow = Flow(again)
        if way == "out" and in_lots & set(party.lower().split()):
            signs.whole.add(party)
            if bought := [n for w, n in paid.items() if w >= week - SPAN]:
                flow = Flow(sum(bought) / len(bought))  # the size of one, not the average with the weeks it skipped
                signs.missed += 0 if paid.get(week - 1) else flow.level
        (signs.pays if way == "in" else signs.costs)[party] = flow
        if way == "in":
            quarter = [paid.get(w, 0) for w in range(since, min(since + SPAN, week))]
            once = max(sum(quarter) / len(quarter), flow.level - flow.slope * SPAN)
            back = sum(n for w, n in flows.get(("out", party), {}).items() if w >= week - SPAN)
            came = sum(n for w, n in paid.items() if w >= week - SPAN)
            if back and min(back, came) >= ROUND_TRIP * max(back, came) and party not in names:
                signs.round_trip[party] = came / total
                signs.pays[party] = Flow(came / SPAN)  # the sums that go round may grow, and no trade does
            elif flow.slope < 0 and flow.level < FADING * once:
                signs.leaving[party] = (flow.level, once)
            elif flow.slope < 0 and flow.slope * YEAR < -0.2 * once and party not in names:
                signs.shrinking[party] = (flow.level, once)
    for party in signs.round_trip:
        if party in signs.costs:
            signs.costs[party] = Flow(max(signs.costs[party].level, signs.pays[party].level))
    goods = [p for (way, p) in flows if way == "out" and p in signs.costs and p not in names and p not in signs.whole and p not in signs.round_trip]
    signs.goods = max(goods, key=lambda p: signs.costs[p].level, default="")
    if signs.leaving and not signs.round_trip and goods:
        largest = signs.costs[signs.goods]
        gone = sum(once for _, once in signs.leaving.values())  # in the end it buys less by no more than what its customers took away
        largest.slope = min(largest.slope, -min(gone / SPAN, BUYS_LESS * largest.level))
    if signs.sales and signs.season and sum(signs.season.values()) > 2 * sum(f.level for f in signs.costs.values()) * len(signs.season):
        signs.lots, signs.season = signs.season, {}  # far above its everyday trade: bought only when there is room
        signs.advance = bool(bought_by)
    return signs


def spent_on(statement: Any, since: int, week: int, history: Any = None) -> bool | None:
    """What a first step of new trade was spent on, from the account alone: True when it went to something the business did not pay for
    before, False when it was drawn as cash (closed files 2 and 3), None when nothing new shows yet."""
    found = [r for r in rows(history) + rows(statement) if r[0] < week and r[1] == "out"]
    before = {party for w, _, party, _ in found if w < since}
    new = {party for w, _, party, _ in found if w >= since and party not in before}
    if any(re.search(r"\bcash\b|withdraw", party.lower()) for party in new):
        return False
    return True if new else None


def new_trade(signs: Signs, statement: Any, since: int, week: int, history: Any = None) -> tuple[dict[int, float], float]:
    """What was spent on new trade since the first step, by week, and what its new customers pay in a week that `signs` does not count yet."""
    found = sorted({r for r in rows(history) + rows(statement) if r[0] < week})
    old = {(way, party) for w, way, party, _ in found if w < since}
    spent: dict[int, float] = {}
    for w, way, party, n in found:
        if way == "out" and (way, party) not in old and party not in signs.costs:
            spent[w] = spent.get(w, 0.0) + n
    fresh = {party for _, way, party, _ in found if way == "in" and (way, party) not in old and party not in signs.pays}
    return spent, sum(n for w, way, party, n in found if way == "in" and party in fresh and w >= week - 2) / 2


def sold_elsewhere(signs: Signs, statement: Any, week: int, stopped: dict[str, int], names: set[str], after: int) -> None:
    """For a supplier whose customer stopped trading. Until what that customer took can be seen sold to others, the customer counts at
    what it used to pay, and the forecast says what part returns and when. Once it is seen, the account itself speaks.
    `stopped`: the customers that stopped, by the name on the statement, with the week of the last payment or later."""
    flows = _flows([r for r in rows(statement) if r[0] < week])
    seen = []
    for party, at in stopped.items():
        paid = flows.get(("in", party))
        if not paid or party not in signs.pays:
            continue
        signs.leaving.pop(party, None)
        last = max(paid)
        before = [paid.get(w, 0) for w in range(last - SPAN, last + 1) if paid.get(w, 0)]
        if week - last > after + 1:
            seen.append(last)
            signs.pays[party] = Flow(0.0)
        else:
            signs.pays[party] = Flow(_middle(before))
    for (way, party), paid in flows.items() if seen else ():
        if way != "in" or party in names or party not in signs.pays:
            continue
        lately = sum(paid.get(w, 0) for w in range(week - 2, week)) / 2
        earlier = sum(paid.get(w, 0) for w in range(max(seen) - 3, max(seen) + 1)) / 4
        if lately > (1 + CLEAR_TREND) * earlier:
            signs.pays[party] = Flow(lately)
            signs.shrinking.pop(party, None)


def tell_apart(all_signs: dict[str, Signs], statements: dict[str, Any], week: int, judged: dict[str, Any] | None = None) -> None:
    """Late or gone: a payer that broke off here is looked for on every other account."""
    flows = {b: _flows([r for r in rows(s) if r[0] < week]) for b, s in statements.items()}
    first = {b: min((w for f in fl.values() for w in f), default=week) for b, fl in flows.items()}
    for name, signs in all_signs.items():
        said = (judged or {}).get(name) or {}
        for party, slow in signs.slowed.items():
            was = now = 0.0
            for other, fl in flows.items():
                paid = fl.get(("in", party))
                if other == name or not paid or party in all_signs[other].slowed and all_signs[other].slowed[party].usual > 3 * slow.usual:
                    continue
                start = max(week - LOOK, slow.since + 1)  # what it paid others before it broke off here says nothing of now
                before = range(first[other], start)
                was += sum(paid.get(w, 0) for w in before) / max(len(before), 1)
                now += sum(paid.get(w, 0) for w in range(start, week)) / max(week - start, 1)
            nothing = slow.last < 0.02 * slow.usual
            slow.kind = LATE if was and now >= 0.5 * was else GONE if nothing else WEAK if was else UNSEEN  # one that is only late still sends a little
            if slow.kind != LATE and signs.goods in signs.costs:  # it sells less to this payer from now on, and buys less for it
                largest = signs.costs[signs.goods]
                largest.slope = min(largest.slope, -BUYS_LESS * largest.level)
            moved = SAID.get(said.get("cause"), 0)
            slow.back = min(max(RETURNS[slow.kind] + (min(moved, 0) if slow.kind == GONE else moved), 0.05), 0.95)  # silence is not a matter of timing
            if said.get("broke_outside") and slow.kind != LATE:
                slow.back *= SHOWN_GONE
            if week <= slow.since + OVERDUE:  # after that, a payer with good papers should have paid
                slow.back = PAPERS.get(said.get("papers"), slow.back)
