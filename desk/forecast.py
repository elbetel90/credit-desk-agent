"""What the book is likely to be worth, played forward week by week to the valuation under the handbook's rules.

Every plan is played over the same outcomes of what nobody can know: whether, and when, a payer that broke off pays
again. It is arithmetic on the signs read from each account (desk/diagnosis.py). Nothing here knows a borrower, a
sector or an amount of one book.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from . import diagnosis
from .diagnosis import GONE, LATE, Flow, Signs

LAST, VALUED = 13, 26  # the last week in which limits are set; the book is valued when this week has closed
INTEREST, WEEKS_OVER, WAITS, HELD = 0.0035, 5, 8, 12  # the handbook: interest, weeks over, an eighth of the opening limit, weeks a stopped debt uses funds
# Provisional, from the closed files:
LEAVES_AFTER = 3  # weeks over its limit in its season after which a sound borrower repays and goes to another bank: two of three in the saved runs; the third traded on
RECOVERED, FALLS, LEAST = 0.36, 0.01, 0.15  # part of the money back when a borrower stops, less for each week it ran on
SECURED_ADDS = 0.10
SKIPPED = 1 / 3  # worth left to a borrower that skipped all it could have sold
SHUNNED, SHUNNED_WEEKS = 0.75, 5  # receipts after security is registered
REPLACED, REPLACED_AFTER = 0.7, 4  # part of a lost customer's trade sold to others, and from which week after its last payment: 0.70 and 0.74 in the two saved accounts that lived to show it
REGAINED, REGAINED_AFTER = 0.95, 9  # the rest was unsold "for two months" (closed file 4)
SOLD_AFTER, MARGIN, UNPROVEN = 7, 1.19, 0.9  # a purchase made whole: weeks until it is sold, for what part of its cost, and that without a buyer who committed
LOST_SALE = 0.6  # part of an everyday lot that was skipped which is missing from the next week's sales: some is sold from stock
LOT_ROOM = 1.3  # this year's lot may be dearer than last year's
SOONEST, LATEST = 10, 13  # weeks from the one in which a payer broke off to the one in which it catches up: 11 in all nine saved accounts that lived to see it, and in closed file 6
PART_OWED, PART_USUAL = 0.3, 0.73  # one that pays others less too, or that no other account shows paying, sends only this part of what it owes, and then of what was usual (two saved accounts)
OUTCOMES = 40
CANNOT_REPAY = 0.012  # one whose debt still grows by more than this part of its opening limit a week before the valuation cannot repay. Not of its debt: lending more would make it look better
LOOKS_BACK = 8  # weeks before the valuation over which that is seen: one that buys in lots owes more in one week and less in the next
# New trade to take the place of a customer that leaves, paid for in steps (closed files 2 and 3): the first step as a part of
# what it asks for, the next ones as a part of what is left, and what each birr spent adds to a week's surplus once it sells.
TRIAL, STEP, BRINGS, SELLS_AFTER = 0.05, 0.34, (0.45, 0.55), 3  # brings: the half of closed file 2; it also gives back the path of the quarter in the brief
VENTURE = "its own new trade"
CLEAR_PCT = 10  # a gain or a loss under this share of what is drawn is within the error of the forecast


@dataclass
class Account:
    limit: int
    drawn: int
    opening: int
    worth: int
    waiting: int = 0
    over: int = 0
    stopped: bool = False
    stopped_for: int = 0  # weeks since it stopped
    secured: bool = False
    signs: Signs = field(default_factory=Signs)
    committed: bool = False  # a buyer has paid towards the purchases it makes whole
    venture: float = 0.0  # what it still asks for to build new trade
    asks: float = 0.0
    asked: float | None = None  # the limit its file asks for; None: not known
    works: float = 0.5  # chance that this new trade is real
    tried: bool = False  # the first step was made
    paid: dict[int, float] = field(default_factory=dict)  # week: spent on new trade already, by its account
    sells: float = 0.0  # what new customers pay in a week so far, where the signs do not count it yet
    counted: bool = False  # the signs count them: what was spent is then no longer a forecast
    wait: int = 0  # no further step before this week: what the last one was spent on has to show first
    dearer: dict[int, float] = field(default_factory=dict)  # week: the price of what it buys in whole lots, as a part of now's


@dataclass
class End:
    value: float
    stops: dict[str, int]
    peak: dict[str, float]
    need: dict[str, list[float]]  # what each has to be able to draw in each week from now
    drawn: dict[str, float]
    ran_out: set[str]  # those that stopped, without those that were only over their limit at the end
    first: dict[str, float]  # the limits of the first week
    lost: set[str]  # all that are valued as lost: stopped, over the limit, or unable to repay


def account(line: dict[str, Any], opening: int, worth: int, signs: Signs, judged: dict[str, Any] | None = None, stopped_for: int = 0) -> Account:
    whole = lambda key: line[key] if type(line.get(key)) is int else 0
    return Account(whole("limit"), whole("drawn"), opening or whole("limit"), worth, whole("suppliers_waiting"), whole("weeks_over_limit"),
                   line.get("status", "trading") != "trading", stopped_for, line.get("security", "none") != "none", signs,
                   (judged or {}).get("proof") == "proven" or signs.advance)


def outcomes(accounts: dict[str, Account], week: int, seed: int = 0, count: int = OUTCOMES) -> list[dict[tuple[str, str], int]]:
    """Possible returns of the payers that broke off: week of return, or none. One payer is one payer for all it pays."""
    draw = random.Random(seed)
    who: dict[str, list[str]] = defaultdict(list)
    for name, a in sorted(accounts.items()):
        for payer in a.signs.slowed if not a.stopped else ():
            who[payer].append(name)
    new = [n for n, a in sorted(accounts.items()) if (a.venture or a.paid) and not a.stopped]
    found, count = [], count if who or new else 1
    # Evenly spread and shuffled, so that a chance of one half comes true in half of the outcomes and not in a third of them.
    spread = {who_or_new: draw.sample(range(count), count) for who_or_new in [*new, *sorted(who)]}
    for i in range(count):
        one = {(n, VENTURE): draw.uniform(*BRINGS) for n in new if (spread[n][i] + 0.5) / count < accounts[n].works}
        for payer, names in sorted(who.items()):
            broke = min(accounts[n].signs.slowed[payer].since for n in names)
            soonest = max(broke + SOONEST, week)
            luck, at = (spread[payer][i] + 0.5) / count, draw.randint(soonest, max(broke + LATEST, soonest + 3))
            one |= {(name, payer): at for name in names if luck < accounts[name].signs.slowed[payer].back}
        found.append(one)
    return found


def _ahead(signs: Signs, now: int, t: int) -> float:
    """The most its everyday trade will draw on top from `now` to the valuation."""
    run = most = 0.0
    for w in range(now, VALUED + 1):
        k = t + w - now + 1
        run += sum(f.at(k) for f in signs.costs.values()) - sum(f.at(k) for f in signs.pays.values()) - sum(x.now for x in signs.slowed.values())
        run += signs.season.get(w, 0) - (0 if signs.lots else signs.sales.get(w, 0))
        most = max(most, run)
    return most


def lump(signs: Signs) -> float:
    """Room for one who buys in whole lots: a week without sales must not keep it from buying the next one."""
    return LOST_SALE * max((signs.costs[p].level for p in signs.whole if p in signs.costs), default=0.0)


@dataclass
class Course:
    """What does not depend on any limit, added up once for all plans and outcomes: for each borrower and week from now."""
    net: dict[str, list[float]]  # money out less money in, without payers that broke off and customers who also borrow here
    buyers: dict[str, list[tuple[str, list[float]]]]  # the last: who, and what it pays in each week
    last: dict[str, float]  # what its everyday trade will draw on top after the last week in which limits are set
    shares: dict[str, dict[str, float]]  # which part of its bills goes to another borrower, who waits when it has to wait


def course(accounts: dict[str, Account], names: dict[str, str], week: int) -> Course:
    ids = {n: i for i, n in names.items()}
    net, buyers, shares = {}, {}, {}
    for n, a in accounts.items():
        s, out = a.signs, []
        ours = {p for p in s.pays if p in ids}
        for now in range(week, VALUED + 1):
            t = now - week + 1
            price = a.dearer.get(now, a.dearer[max(a.dearer)] if a.dearer and now > max(a.dearer) else 1)
            out.append(sum(f.at(t) * (price if p in s.whole else 1) for p, f in s.costs.items()) - sum(f.at(t) for p, f in s.pays.items() if p not in ours)
                       + s.season.get(now, 0) - (0 if s.lots else s.sales.get(now, 0)))
        net[n] = out
        buyers[n] = [(ids[p], [s.pays[p].at(t) for t in range(1, VALUED - week + 2)]) for p in ours]
        bills = sum(f.level for f in s.costs.values()) or 1
        shares[n] = {ids[p]: f.level / bills for p, f in s.costs.items() if p in ids and ids[p] != n}
    last = {n: _ahead(a.signs, LAST + 1, LAST - week + 1) + lump(a.signs) for n, a in accounts.items()}
    return Course(net, buyers, last, shares)


def play(accounts: dict[str, Account], names: dict[str, str], week: int, returned: dict[tuple[str, str], int],
         caps: dict[str, float] | None = None, funds: float | None = None, order: list[str] = (), secure: frozenset[str] = frozenset(),
         limits_by_week: dict[int, dict[str, int]] | None = None, until: int = VALUED, known: Course | None = None,
         floors: dict[str, float] | None = None) -> End:
    """One outcome. Without `caps` every limit stays. With them, each limit follows what its borrower needs, up to its cap and
    as far as the funds go: those first in `order` are served first. No room under its floor is taken from anyone. After the last week the limits stay as they are."""
    known, floors = known or course(accounts, names, week), floors or {}
    drawn = {n: float(a.drawn) for n, a in accounts.items()}
    waiting = {n: float(a.waiting) for n, a in accounts.items()}
    limit = {n: float(a.limit) for n, a in accounts.items()}
    over = {n: a.over for n, a in accounts.items()}
    stops = {n: week - a.stopped_for for n, a in accounts.items() if a.stopped}
    left_us: set[str] = set()  # repaid and gone to another bank: nothing is lost but its worth, and its funds are free again
    shares = known.shares
    peak, earned, needs = dict(drawn), 0.0, {n: [] for n in accounts}
    could, skipped, sales = defaultdict(float), defaultdict(float), defaultdict(float)
    unpaid: dict[str, float] = defaultdict(float)
    left, spent = {n: a.venture for n, a in accounts.items()}, defaultdict(list)
    first: dict[str, float] = {}
    then = dict(drawn)  # what each owed some weeks before the end
    short = defaultdict(float, {n: a.signs.missed * LOST_SALE for n, a in accounts.items() if a.signs.missed})  # goods it did not buy, so that it cannot sell them
    for now in range(week, until + 1):
        t = now - week
        if now == until - LOOKS_BACK + 1:
            then = {n: drawn[n] + waiting[n] for n in drawn}
        net, lot, step = {}, {}, {}
        for n, a in accounts.items():
            if n in stops:
                continue
            s, money = a.signs, 0.0
            for buyer, pays in known.buyers[n]:
                gone = stops.get(buyer)
                money += pays[t] if gone is None else pays[t] * (REGAINED if now - gone >= REGAINED_AFTER else REPLACED if now - gone >= REPLACED_AFTER else 0)
            for payer, slow in s.slowed.items():
                at = returned.get((n, payer))
                if at is None or now < at:
                    money += slow.now if slow.kind != GONE else 0
                else:
                    owed, usual = (1, 0.95) if slow.kind == LATE else (PART_OWED, PART_USUAL)
                    money += slow.usual * usual + (owed * (slow.owed + (slow.usual - slow.now) * (at - week)) if now == at else 0)
            if n in secure and now < week + SHUNNED_WEEKS:
                money *= SHUNNED
            net[n] = known.net[n][t] - money + unpaid.pop(n, 0.0) - sales.pop((n, now), 0.0)
            if n in secure and now < week + SHUNNED_WEEKS:
                net[n] += sum(f.at(t + 1) for p, f in s.pays.items() if p not in names.values()) * (1 - SHUNNED)
            if (n, VENTURE) in returned:
                brings = returned[n, VENTURE]
                before = 0 if a.counted else max(sum(x for w, x in a.paid.items() if now - w >= SELLS_AFTER) * brings, a.sells)
                net[n] -= before + sum(x for w, x in spent[n] if now - w >= SELLS_AFTER) * brings
            lot[n] = s.lots.get(now, 0) * LOT_ROOM if a.committed else 0
            # After the first step its account shows whether it is real; only then come the others.
            tried = a.tried or spent[n]
            step[n] = 0 if left[n] <= 1 or not a.wait <= now <= LAST or tried and (n, VENTURE) not in returned else min(max(left[n] * STEP, a.asks * TRIAL) if tried else a.asks * TRIAL, left[n])
        if limits_by_week is not None:
            limit |= limits_by_week.get(now, {})
        elif caps is not None and now <= LAST:
            want = {}
            for n in net:
                least = drawn[n] + waiting[n] + net[n] + short.get(n, 0.0)
                if now == LAST:  # what is set now has to last
                    least += known.last[n]
                want[n] = (least + max(net[n], 0) + lot[n] + step[n]) * 1.03
                if step[n]:  # it spends on new trade what was lent for that, above the limit it had
                    want[n] = max(want[n], max(accounts[n].limit, 0 if accounts[n].tried else accounts[n].opening) + sum(x for _, x in spent[n]) + step[n])
                # A small step is paid to find out. Where its account then shows no new trade, no more is lent: what was false costs the step, not the whole request.
                a = accounts[n]
                known_false = (n, VENTURE) not in returned and (a.tried and now > week or spent[n] and now > spent[n][0][0])
                want[n] = max(min(want[n], drawn[n] if known_false else caps[n]), drawn[n])
            used = sum(drawn[n] for n, at in stops.items() if now - at < HELD)
            # Room that is not wanted is open until another wants it.
            level = {n: max(min(limit[n], max(want[n], floors.get(n, 0))), drawn[n]) for n in net}
            used += sum(level.values())
            for n in list(order) + [n for n in net if n not in order]:
                if n in level and want[n] > level[n]:
                    if want[n] <= max(limit[n], drawn[n]) or used < funds:
                        more = min(want[n] - level[n], max((funds if funds is not None else 1e12) - used, max(limit[n], drawn[n]) - level[n] if used < funds else 0))
                        level[n], used = level[n] + max(more, 0), used + max(more, 0)
            for n in net:
                limit[n] = max(level[n], min(limit[n], caps[n]) if used <= funds - max(min(limit[n], caps[n]) - level[n], 0) else 0)
                used += max(limit[n], drawn[n]) - max(level[n], drawn[n])
        first = first or dict(limit)
        ended = []
        for n in net:
            a, need = accounts[n], drawn[n] + waiting[n] + net[n]
            if lot[n]:
                could[n] += lot[n]
                if need + lot[n] <= limit[n]:
                    need += lot[n]
                    sales[n, now + SOLD_AFTER] += lot[n] * MARGIN
                else:
                    skipped[n] += lot[n]
            if step[n]:  # a part of a step is a smaller step
                part = min(step[n], limit[n] - need, limit[n] - max(a.limit, 0 if a.tried else a.opening) - sum(x for _, x in spent[n]))
                if part >= step[n] / 4:
                    need += part
                    left[n] -= part
                    spent[n].append((now, part))
            need += short.pop(n, 0.0)
            needs[n].append(max(need, 0.0))
            for p in a.signs.whole:
                if p not in a.signs.costs:
                    continue
                size = a.signs.costs[p].at(t + 1)
                pays = a.dearer.get(now + 1, 1) >= 0.99 * a.dearer.get(now, 1)  # bought while its price falls it is sold at a loss
                could[n] += size if pays else 0
                if need > limit[n]:  # it does not fit: not bought this week, and not sold in the next
                    need -= size
                    skipped[n] += size if pays else 0
                    short[n] += size * LOST_SALE
            need = max(need, 0.0)
            # Bills are paid even when that takes it over its limit, after suppliers have waited for a part.
            before, waiting[n] = waiting[n], min(max(need - limit[n], 0), a.opening / WAITS)
            for supplier, share in shares[n].items():
                unpaid[supplier] += max(waiting[n] - before, 0) * share
            drawn[n] = need - waiting[n]
            over[n] = over[n] + 1 if drawn[n] > limit[n] + 1 else 0
            peak[n] = max(peak[n], need)
            earned += INTEREST * drawn[n]
            if over[n] >= LEAVES_AFTER and a.signs.season and not a.signs.slowed and not a.signs.round_trip:
                left_us.add(n)
                drawn[n] = waiting[n] = over[n] = 0
            if over[n] >= WEEKS_OVER or n in left_us:
                ended.append(n)
        stops |= {n: now for n in ended}
    value, lost = earned, set()
    for n, a in accounts.items():
        if n in left_us:
            continue
        loses = drawn[n] + waiting[n] - then[n] > CANNOT_REPAY * a.opening * min(LOOKS_BACK, until - week + 1) or sum(a.signs.round_trip.values()) > 0.25
        if n in stops or over[n] or loses and drawn[n] > 0:  # the valuers treat one that cannot repay as if it had stopped
            lost.add(n)
            if not a.stopped:
                back = max(RECOVERED - FALLS * stops.get(n, VALUED), LEAST) + (SECURED_ADDS if n in secure or a.secured else 0)
                value -= drawn[n] * (1 - back)
        else:
            value += a.worth * (1 - (1 - SKIPPED) * (skipped[n] / could[n] if could[n] else 0))
    stops = {n: w for n, w in stops.items() if n not in left_us}
    return End(value, {n: w for n, w in stops.items() if not accounts[n].stopped} | {n: until for n in over if over[n] and n not in stops}, peak, needs, drawn, {n for n in stops if not accounts[n].stopped}, first, lost)
