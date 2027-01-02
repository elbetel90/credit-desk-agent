"""One plan for the whole book and the whole quarter, made anew every week from what is known by then.

A limit that helps one borrower takes funds from the others, and a borrower that fails takes those who live on its payments
with it. So no change is judged alone. For each borrower a ceiling is looked for, up to which the desk follows what
it needs: none beyond what it draws, its present limit, or more. Whole books of ceilings are played forward (desk/forecast.py)
within the desk's funds, beside doing nothing, and the best one is kept. Nothing here knows a borrower, a sector or an amount.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .forecast import CLEAR_PCT, HELD, LOT_ROOM, OUTCOMES, Account, End, course, lump, outcomes, play

PASSES = 2
CLEAR_BOOK = 0.02  # a plan has to be worth this part of all that is drawn more than doing nothing
FIRST_LOOK = 12  # outcomes looked at while searching; the plan that is kept is measured on all of them
ROOM = 1.04  # what is needed may be a little more than forecast
UNASKED = 1.6  # of the opening limit: cover for a borrower that did not ask, such as a sound supplier whose customers stopped
SURE = 0.8  # covered in this share of the outcomes


@dataclass
class Plan:
    week: int
    caps: dict[str, float]
    order: list[str]
    value: float
    still: float  # what doing nothing is worth
    limits: dict[str, int]  # what to set this week
    stops: dict[str, int] = field(default_factory=dict)  # chance in a hundred that each stops before the valuation, as planned
    stops_still: dict[str, int] = field(default_factory=dict)  # and with nothing changed


PARTS = (0.6, 0.7, 0.8, 0.9)  # of what new trade would draw if all of its request were lent


class Planner:
    def __init__(self, accounts: dict[str, Account], names: dict[str, str], week: int, funds: int, group_cap: int | None = None):
        self.accounts, self.names, self.week, self.funds, self.cap = accounts, names, week, funds, group_cap
        self.cases = outcomes(accounts, week, count=OUTCOMES)
        self.live = [n for n, a in accounts.items() if not a.stopped]
        self._seen: dict[tuple, float] = {}
        self.known, self.floors = course(accounts, names, week), {}
        self.refused: set[str] = set()  # no more room for these: a raise was refused, and its funds go to the next best use

    def _all(self, caps: dict[str, float] | None, order: list[str], cases: list, secure: frozenset[str] = frozenset()) -> list[End]:
        return [play(self.accounts, self.names, self.week, c, caps, self.funds if caps is not None else None, order, secure, known=self.known, floors=self.floors)
                for c in cases]

    def value(self, caps: dict[str, float] | None, order: list[str], cases: list, secure: frozenset[str] = frozenset()) -> float:
        key = (tuple(sorted(caps.items())) if caps is not None else None, tuple(order), len(cases), secure)
        if key not in self._seen:
            ends = self._all(caps, order, cases, secure)
            self._seen[key] = sum(e.value for e in ends) / len(ends)
        return self._seen[key]

    def _choices(self, free: list[End]) -> dict[str, list[float]]:
        """For each borrower: no more than it draws, what it has, and what it would need if money were no matter. For new trade also less than that."""
        found = {}
        for n in self.live:
            a = self.accounts[n]
            most = max(max(e.need[n], default=0) for e in free) * ROOM
            usual = sorted(max(e.need[n], default=0) for e in free)[len(free) // 2] * ROOM
            top = self.cap or 1e12
            if a.asked is not None:  # nobody is lent far more than it asked for, or than it had when it asked for nothing
                top = min(top, max(a.asked, a.opening * UNASKED, a.limit, a.drawn))
            if n in self.refused:
                top = float(max(a.limit, a.drawn))
            lots = sorted(a.signs.lots) if a.committed else []
            room = a.drawn + a.waiting + max(sum(f.level for f in a.signs.costs.values()) - sum(f.level for f in a.signs.pays.values()), 0) * 4
            steps = {min(max((room + LOT_ROOM * sum(a.signs.lots[w] for w in lots[:k])) * ROOM, a.drawn), top) for k in range(1, len(lots))}
            if a.venture > 0:  # new trade that closes the gap needs less than the whole request
                steps |= {min(a.drawn + part * (max(most, a.drawn) - a.drawn), top) for part in PARTS}
            found[n] = sorted(steps | {max(float(a.drawn), self.floors.get(n, 0)), float(max(a.limit, a.drawn)), min(max(usual, a.drawn), top), min(max(most, a.drawn), top), min((a.drawn + most) / 2, top)})
        return found

    def best(self) -> Plan:
        """Looks from several starts: every limit as it is, the sound ones served first with all they will need, and each new trade paid for. A plan that is not
        clearly better than doing nothing is not followed: then every limit stays."""
        few = self.cases[:: max(len(self.cases) // FIRST_LOOK, 1)][:FIRST_LOOK]
        free = self._free()
        ill = {n: sum(n in e.lost for e in free) / len(free) for n in self.live}
        # While the desk is over its funds no limit can be raised, so room lent out may never come back. What a sound borrower
        # will need up to the valuation is therefore not lent, even when it stands empty now.
        for n in self.live:
            a = self.accounts[n]
            season = a.signs.season and sum(a.signs.sales.values()) >= 0.8 * sum(a.signs.season.values())  # it paid back a year ago
            if (ill[n] < 0.5 or season) and not a.signs.round_trip:
                peaks = sorted(max(e.need[n], default=0) for e in free)
                self.floors[n] = min(peaks[len(peaks) // 2] * ROOM, a.limit) if not a.signs.lots or not a.committed else a.limit
        for n in self.live:  # whoever goes on trading has to be able to buy what it sells next, also one that earns too little
            a = self.accounts[n]
            if lump(a.signs) and sum(n in e.ran_out for e in free) < 0.5 * len(free):
                self.floors[n] = max(self.floors.get(n, 0), min(a.drawn + a.waiting + lump(a.signs), a.limit))
        # Only a need with a date, a season, keeps its room empty until then. What the others may need later is found when it comes:
        # room kept for one is room that another cannot draw.
        self.floors = {n: f if (a := self.accounts[n]).signs.season else min(f, a.drawn + a.waiting + lump(a.signs)) for n, f in self.floors.items()}
        self._seen = {}
        choices = self._choices(free)
        kept = {n: float(max(a.limit, a.drawn)) for n, a in self.accounts.items()}
        # Sound: it can repay at the end when it gets what it needs now. Of those, the ones that lose the book most when they stop come first.
        loses = {n: self.accounts[n].worth + 0.7 * self.accounts[n].drawn for n in self.live}
        sound_first = sorted(self.live, key=lambda n: (round(ill[n], 1), -loses[n]))
        starts = [kept, kept | {n: choices[n][-1] if ill[n] < 0.5 else float(max(self.accounts[n].drawn, 1)) for n in self.live}]
        lost = {n for n in self.live if ill[n] >= 0.5 or self.accounts[n].signs.round_trip}
        starts = [(caps, sound_first) for caps in starts]
        # New trade is paid for in steps, which no change of one borrower alone can bring about: it is tried as a whole, the room of those who are lost paying for it.
        for n in [n for n in self.live if self.accounts[n].venture]:
            caps = kept | {m: float(max(self.accounts[m].drawn, 1)) for m in lost} | {n: choices[n][-1]}
            starts.append((caps, [n] + [m for m in sound_first if m != n]))
        # So are lots that a buyer has paid towards: they need room in their weeks, and the idle room of the others, above its floor, pays.
        idle = {m: choices[m][0] for m in self.live}
        for n in [n for n in self.live if self.accounts[n].venture or self.accounts[n].committed and self.accounts[n].signs.lots]:
            starts.append((idle | {n: choices[n][-1]}, [n] + [m for m in sound_first if m != n]))
        found = [self._climb(*start, choices, few) for start in starts]
        caps, order = max(found, key=lambda f: self.value(*f, self.cases))
        now = self.value(caps, order, self.cases)
        for n in self.live:  # room is taken from no one for a gain that is within the error of the forecast
            if caps[n] < kept[n] and self.value(caps | {n: kept[n]}, order, self.cases) > now - self.clear(n):
                caps = caps | {n: kept[n]}
                now = self.value(caps, order, self.cases)
        ends, still = self._all(caps, order, self.cases), self._all(None, [], self.cases)
        mean = lambda ends: sum(e.value for e in ends) / len(ends)
        share = lambda ends, n: round(100 * sum(n in e.stops for e in ends) / len(ends))
        limits = self._limits(caps, order, ends)
        if mean(ends) < mean(still) + CLEAR_BOOK * sum(a.drawn for a in self.accounts.values()):
            caps, ends, limits = kept, still, {n: max(self.accounts[n].limit, 1) for n in self.live}
            # Funds that lie idle may still pay for lots that a buyer has paid towards: a small gain, but a safe one when no outcome is the worse for it.
            lots = [n for n in self.live if self.accounts[n].committed and self.accounts[n].signs.lots]
            first = lots + [n for n in order if n not in lots]
            only = kept | {n: choices[n][-1] for n in lots}
            safe = self._all(only, first, self.cases) if lots else still
            if mean(safe) > mean(still) + 1 and all(new.value >= old.value - 1 for new, old in zip(safe, still)):
                caps, order, ends, found = only, first, safe, self._limits(only, first, safe)
                limits |= {n: max(found[n], limits[n]) for n in lots}
        return Plan(self.week, caps, order, mean(ends), mean(still), limits,
                    {n: share(ends, n) for n in self.live}, {n: share(still, n) for n in self.live})

    def _free(self) -> list[End]:
        """What each needs, and who still stops, if money were no matter."""
        loose = Planner.__new__(Planner)
        loose.__dict__ = self.__dict__ | {"funds": 10 ** 12, "_seen": {}, "floors": {}}
        return loose._all({n: 1e12 for n in self.accounts}, [], self.cases)

    def _climb(self, caps: dict[str, float], order: list[str], choices: dict[str, list[float]], cases: list) -> tuple[dict[str, float], list[str]]:
        now = self.value(caps, order, cases)
        for _ in range(PASSES):
            before = now
            for n in order:
                for c in choices[n]:
                    if c != caps[n] and (v := self.value(caps | {n: c}, order, cases)) > now + 1:
                        caps, now = caps | {n: c}, v
            for n in list(order):  # first, or last
                rest = [m for m in order if m != n]
                for other in ([n, *rest], [*rest, n]):
                    if other != order and (v := self.value(caps, other, cases)) > now + 1:
                        order, now = other, v
            if now <= before + 1:
                break
        return caps, order

    def clear(self, name: str) -> int:
        """The least gain or loss that means something for this borrower."""
        return max(1, round(self.accounts[name].drawn * CLEAR_PCT / 100))

    def differs(self, plan: Plan, name: str, limit: int) -> int:
        """What the book gains when this borrower's ceiling is another one than planned."""
        return round(self.value(plan.caps | {name: float(limit)}, plan.order, self.cases) - plan.value)

    def secured(self, plan: Plan, name: str) -> int:
        """What the book gains when its stock is registered now."""
        return round(self.value(plan.caps, plan.order, self.cases, frozenset({name})) - plan.value)

    def _limits(self, caps: dict[str, float], order: list[str], ends: list[End]) -> dict[str, int]:
        """What the plan sets this week. The outcomes differ little in the first week: most of them have to be covered.
        Together they stay within the funds: the last served gives way first."""
        found = {}
        for n in self.live:
            set_to = sorted(e.first.get(n, self.accounts[n].limit) for e in ends)
            found[n] = max(round(set_to[min(int(SURE * len(set_to)), len(set_to) - 1)]), self.accounts[n].drawn, 1)
            if found[n] <= self.accounts[n].drawn + 1 and self.accounts[n].limit < self.accounts[n].drawn:
                found[n] = self.accounts[n].limit  # a limit raised to what is drawn already gives it nothing
        used = sum(max(found.get(n, 0), a.drawn) for n, a in self.accounts.items() if not a.stopped or a.stopped_for < HELD)
        for raised in (True, False):
            for n in reversed([n for n in order if n in found]):
                a = self.accounts[n]
                if used > self.funds and (found[n] > a.limit) == raised:  # being over the funds only stops raises: a floor is kept
                    give = min(used - self.funds, found[n] - max(a.limit if raised else min(self.floors.get(n, 0), a.limit), a.drawn))
                    found[n], used = found[n] - give, used - give
        return {n: max(int(limit), min(self.accounts[n].drawn, self.accounts[n].limit), 1) for n, limit in found.items()}  # the desk takes whole amounts only
