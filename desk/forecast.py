"""What the book is likely to be worth if nothing is changed, and what one change would add to it.

The whole desk is played forward from this week to the valuation under the handbook's rules, once with every limit
as it is and once with the change, over the same outcomes of what nobody can know: whether, and when, a payer that
slowed pays again. It is arithmetic on each account. Nothing here knows a borrower, a sector or an amount of one book.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from .facts import FADING, RECENT, YEAR, fading, rows

VALUED = 26  # the book is valued when this week has closed
INTEREST, WEEKS_OVER, WAITS = 0.0035, 5, 8  # the handbook: a week's interest, weeks over the limit, an eighth of the opening limit
# Provisional, from the closed files and not from a run:
RECOVERED, SECURED_ADDS = 0.30, 0.10  # part of the money back when a borrower stops
SKIPPED = 1 / 3  # worth left to a borrower that had to skip what it could have sold
SHUNNED, SHUNNED_WEEKS = 0.75, 5  # receipts after security is registered
REPLACED, REPLACED_AFTER = 0.5, 8  # part of a lost customer's trade found elsewhere, and after how long
RETURNS = {"timing": 0.7, "unclear": 0.5, "none": 0.6, "lasting": 0.35}  # chance that a slowed payer pays again, by the cause judged
BROKEN = 0.1  # the same when a record outside the account shows that something broke
STEADY = 0.7  # a party seen in this share of the weeks of a year is steady
SOONEST, LATEST = 1, 12  # weeks until it does
OUTCOMES = 60
CLEAR_PCT = 10  # a gain or a loss under this share of what is drawn is within the error of the forecast


@dataclass
class Account:
    """One borrower as its statement shows it, in amounts a week."""
    limit: int
    drawn: int
    opening: int
    worth: int
    waiting: int = 0
    over: int = 0
    stopped: bool = False
    out: float = 0.0
    pays: dict[str, float] = field(default_factory=dict)  # steady money in, by payer
    slowed: dict[str, tuple[float, float, float]] = field(default_factory=dict)  # payer: now, usual, owed since it slowed
    season: dict[int, float] = field(default_factory=dict)  # week: money out beyond its usual, as a year ago
    lot: int = 0  # one purchase that is made whole or not at all
    lot_week: int = 0
    back: float = RETURNS["unclear"]


@dataclass
class End:
    value: float
    stops: dict[str, int]
    peak: dict[str, float]


def _pace(paid: dict[int, int], first: int, week: int) -> float:
    """What goes to or comes from one party in a week. One seen most weeks: its last weeks. One seen now and then, as with
    goods bought in lots: the average of the time shown, because four weeks hold a whole lot or none."""
    if sum(w >= week - 2 * RECENT for w in paid) >= RECENT:
        return sum(n for w, n in paid.items() if w >= week - RECENT) / RECENT
    return sum(paid.values()) / (week - first) if len(paid) >= 3 else 0.0


def _year(paid: dict[int, int], week: int) -> tuple[float, dict[int, float]]:
    """The same party with a year of it known: its steady pace, and what comes on top in each coming week. One seen now
    and then is expected to move as it did a year ago; a steady one only where last year stands out from its usual."""
    last = {w: paid.get(w, 0) for w in range(week - YEAR, week)}
    coming = range(week, VALUED + 1)
    if min(paid) >= week - 2 * RECENT:
        return _pace(paid, week - 2 * RECENT, week), {}  # new: last year says nothing of it
    if sum(n > 0 for n in last.values()) < STEADY * YEAR:
        return 0.0, {w: float(last[w - YEAR]) for w in coming if last.get(w - YEAR)}
    usual = sorted(last.values())[YEAR // 2]
    odd = lambda w: f if not 0.5 <= (f := paid.get(w - YEAR, usual) / usual) <= 1.5 else 1.0
    pace = _pace(paid, week - YEAR, week) / max(sum(odd(w) for w in range(week - RECENT, week)) / RECENT, 0.1)
    return pace, {w: pace * (odd(w) - 1) for w in coming if odd(w) != 1}


def account(line: dict[str, Any], opening: int, worth: int, statement: Any, history: Any, week: int, judged: dict[str, Any] | None = None) -> Account:
    judged = judged or {}
    found = [r for r in rows(statement) if r[0] < week]
    past = sorted({r for r in rows(history) + found if r[0] < week})
    whole = lambda key: line[key] if type(line.get(key)) is int else 0
    a = Account(whole("limit"), whole("drawn"), opening or whole("limit"), worth, whole("suppliers_waiting"), whole("weeks_over_limit"),
                line.get("status", "trading") != "trading", back=BROKEN if judged.get("broke_outside") else RETURNS.get(judged.get("cause"), RETURNS["unclear"]))
    if not found:
        return a
    first = past[0][0]
    known = first <= week - YEAR  # a whole year is shown
    slow, flows = fading(statement), defaultdict(lambda: defaultdict(int))
    for w, way, party, n in past:
        flows[way, party][w] += n
    lots = []
    for (way, party), paid in flows.items():
        pace, extra = _year(paid, week) if known else (_pace(paid, first, week), {})
        since = range(first, week - RECENT)
        usual = sorted(paid.get(w, 0) for w in since)[len(since) // 2] if len(since) else 0
        now = sum(paid.get(w, 0) for w in range(week - RECENT, week)) / RECENT
        if way == "in" and party in slow and usual > now:
            owed, w = 0.0, week - 1
            while w >= first and paid.get(w, 0) < FADING * usual:
                owed, w = owed + usual - paid.get(w, 0), w - 1
            a.slowed[party] = (now, usual, owed)
            continue
        if way == "in":
            a.pays[party] = pace
        else:
            a.out += pace
            if extra and not pace and sum(extra.values()) > a.limit:
                lots.append((sum(extra.values()), min(extra)))  # more than its whole limit holds: it is not bought unless that is raised
        for w, n in extra.items():
            a.season[w] = a.season.get(w, 0) + (n if way == "out" else -n)
    if judged.get("proof") == "proven" and type(judged.get("has_to_draw")) is int and judged["has_to_draw"] > 0:
        a.lot, a.lot_week, a.season = judged["has_to_draw"], week, {}
    elif lots:  # and what it would be sold for does not come either
        a.lot, a.lot_week = round(max(lots)[0]), max(lots)[1]
        a.season = {}
    return a


def outcomes(accounts: dict[str, Account], week: int, seed: int = 0) -> list[dict[tuple[str, str], int]]:
    """Possible returns of the payers that slowed: week of return, or none. One payer is one payer for all it pays."""
    draw = random.Random(seed)
    who: dict[str, list[str]] = defaultdict(list)
    for name, a in sorted(accounts.items()):
        for payer in a.slowed:
            who[payer].append(name)
    found = []
    for _ in range(OUTCOMES if who else 1):
        one = {}
        for payer, names in sorted(who.items()):
            luck, at = draw.random(), week + draw.randint(SOONEST, LATEST)
            one |= {(n, payer): at for n in names if luck < accounts[n].back}
        found.append(one)
    return found


def play(accounts: dict[str, Account], names: dict[str, str], week: int, returned: dict[tuple[str, str], int], secured: frozenset[str] = frozenset()) -> End:
    """One outcome, week by week. `names` gives each borrower's name, as the other accounts show it."""
    ids = {n: i for i, n in names.items()}
    drawn = {n: float(a.drawn) for n, a in accounts.items()}
    waiting = {n: float(a.waiting) for n, a in accounts.items()}
    over = {n: a.over for n, a in accounts.items()}
    stops = {n: week - REPLACED_AFTER for n, a in accounts.items() if a.stopped}
    peak, earned, skipped, sold = dict(drawn), 0.0, set(), {}
    for now in range(week, VALUED + 1):
        ended = []
        for n, a in accounts.items():
            if n in stops:
                continue
            money = 0.0
            for payer, usual in a.pays.items():
                gone = stops.get(ids.get(payer, ""))
                money += usual if gone is None else usual * REPLACED if now - gone >= REPLACED_AFTER else 0
            for payer, (slow, usual, owed) in a.slowed.items():
                at = returned.get((n, payer))
                if at is None or now < at:
                    money += slow
                else:
                    money += usual + (owed + (usual - slow) * (at - week) if now == at else 0)
            if n in secured and now < week + SHUNNED_WEEKS:
                money *= SHUNNED
            need = drawn[n] + waiting[n] + a.out - money + a.season.get(now, 0)
            if a.lot and now == max(a.lot_week, week):
                if need + a.lot <= a.limit:
                    need, sold[n] = need + a.lot, now + RECENT
                else:
                    skipped.add(n)
            if sold.get(n) == now:
                need -= a.lot
            need = max(need, 0.0)
            # Bills are paid even when that takes it over its limit, after suppliers have waited for a part.
            waiting[n] = min(max(need - a.limit, 0), a.opening / WAITS)
            drawn[n] = need - waiting[n]
            over[n] = over[n] + 1 if drawn[n] > a.limit + 1 else 0
            peak[n] = max(peak[n], need)
            earned += INTEREST * drawn[n]
            if over[n] > WEEKS_OVER:
                ended.append(n)
        stops |= {n: now for n in ended}
    value = earned
    for n, a in accounts.items():
        if n in stops or over[n]:  # the valuers treat one that cannot repay as if it had stopped
            value -= 0 if a.stopped else drawn[n] * (1 - RECOVERED - (SECURED_ADDS if n in secured else 0))
        else:
            value += a.worth * (SKIPPED if n in skipped else 1)
    return End(value, {n: w for n, w in stops.items() if not accounts[n].stopped} | {n: VALUED for n in over if over[n] and n not in stops}, peak)


@dataclass
class Forecast:
    """The book with nothing changed, and what a change would add to it."""
    accounts: dict[str, Account]
    names: dict[str, str]
    week: int

    def __post_init__(self) -> None:
        self.cases = outcomes(self.accounts, self.week)
        self.still = self._all(self.accounts)
        self.value = sum(e.value for e in self.still) / len(self.still)

    def _all(self, accounts: dict[str, Account], secured: frozenset[str] = frozenset()) -> list[End]:
        return [play(accounts, self.names, self.week, c, secured) for c in self.cases]

    def gain(self, name: str, limit: int | None = None, secure: bool = False) -> int:
        """What one change adds to the value of the whole book, those who live on this borrower's payments included."""
        a = self.accounts[name]
        changed = self.accounts | {name: Account(**{**a.__dict__, "limit": a.limit if limit is None else limit})}
        ends = self._all(changed, frozenset({name}) if secure else frozenset())
        return round(sum(e.value for e in ends) / len(ends) - self.value)

    def clear(self, name: str) -> int:
        """The least gain or loss that means something for this borrower."""
        return max(1, round(self.accounts[name].drawn * CLEAR_PCT / 100))

    def stops(self, name: str) -> int:
        """In how many of a hundred outcomes it stops before the valuation if nothing is changed."""
        return round(100 * sum(name in e.stops for e in self.still) / len(self.still))

    def uses(self, name: str) -> int:
        """The most it draws before the valuation in any outcome looked at. Room below this is not idle."""
        return round(max(e.peak[name] for e in self.still))
