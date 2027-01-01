"""Plain arithmetic on a statement, so that no agent has to do it.

A row is "week|in or out|other party|amount". Nothing here knows a borrower, a sector or an amount of one
book: every comparison is between a statement's own last weeks and the weeks before them.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

RECENT = 4  # weeks compared with all the weeks before them
FADING = 0.7  # a payer now bringing less than this share of what it did
YEAR, AHEAD = 52, 10  # the coming weeks are compared with the same ones a year ago
REGULAR = 0.5  # a payer seen in fewer of the earlier weeks than this pays now and then, and cannot be called gone


def rows(statement: Any) -> list[tuple[int, str, str, int]]:
    """Every readable row in a statement, however its answers are nested. Others are left out."""
    if isinstance(statement, dict):
        return rows(statement.get("rows", []))
    found = []
    for item in statement if isinstance(statement, list) else []:
        if isinstance(item, str):
            parts = item.split("|")
            if len(parts) == 4 and parts[1] in ("in", "out"):
                try:
                    found.append((int(parts[0]), parts[1], parts[2], int(parts[3])))
                except ValueError:
                    pass
        else:
            found += rows(item)
    return found


def recent_need(statement: Any, week: int, drawn: int, waiting: int = 0, back: int = 8) -> int:
    """The most a borrower has needed lately: what it draws and owes suppliers now, or what it drew in one of the
    last weeks. The drawn amount moves by each week's money out less money in, so earlier amounts follow from now's."""
    net: dict[int, int] = defaultdict(int)
    for at, way, _, amount in rows(statement):
        if week - back <= at < week:
            net[at] += amount if way == "out" else -amount
    most, was = drawn + waiting, drawn
    for at in sorted(net, reverse=True):
        was -= net[at]
        most = max(most, was)
    return most


def facts(statement: Any, limit: int | None = None, drawn: int | None = None) -> dict[str, Any]:
    """Empty when there are too few weeks to compare."""
    found = rows(statement)
    if not found:
        return {}
    first, last = min(r[0] for r in found), max(r[0] for r in found)
    start = last - RECENT + 1
    before, recent = start - first, RECENT
    if before < 1:
        return {}
    money: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])  # (way, party): before, recent
    paid: dict[tuple[str, str], set[int]] = defaultdict(set)  # the earlier weeks each one appears in
    for week, way, party, amount in found:
        money[way, party][week >= start] += amount
        if week < start:
            paid[way, party].add(week)
    regular = {key for key, weeks in paid.items() if len(weeks) >= REGULAR * before}
    total = {way: [sum(v[i] for (w, _), v in money.items() if w == way) for i in (0, 1)] for way in ("in", "out")}
    net = round((total["in"][1] - total["out"][1]) / recent)
    out: dict[str, Any] = {
        "weeks": f"{start} to {last}, compared with {first} to {start - 1}",
        "weekly_in": [round(total["in"][1] / recent), round(total["in"][0] / before)],
        "weekly_out": [round(total["out"][1] / recent), round(total["out"][0] / before)],
        "weekly_surplus": [net, round((total["in"][0] - total["out"][0]) / before)],
        "payers_fading_or_gone": [f"{p}: {round(v[1] / recent)} a week, was {round(v[0] / before)}" for (w, p), v in money.items()
                                  if w == "in" and (w, p) in regular and v[1] / recent < FADING * v[0] / before],
        "irregular_payers": [f"{p}: paid in {len(paid[w, p])} of the {before} earlier weeks, {v[1]} since" for (w, p), v in money.items()
                             if w == "in" and v[0] and (w, p) not in regular],
        "new_payers": [f"{p}: {v[1]}" for (w, p), v in money.items() if w == "in" and not v[0]],
        "new_payments_out": [f"{p}: {v[1]}" for (w, p), v in money.items() if w == "out" and not v[0]],
        "paid_both_ways": sorted(p for w, p in money if w == "in" and ("out", p) in money),
    }
    if limit is not None and drawn is not None:
        out["unused_room"] = limit - drawn
        if net < 0:
            out["weeks_of_room"] = round(max(limit - drawn, 0) / -net, 1)
    return {k: v for k, v in out.items() if v != []}


def _between(found: list[tuple[int, str, str, int]], first: int, last: int, way: str | None = None, party: str | None = None) -> int:
    return sum(a for w, d, p, a in found if first <= w <= last and way in (None, d) and party in (None, p))


def fading(statement: Any) -> dict[str, tuple[int, int]]:
    """Regular payers now bringing much less: what each pays a week lately, and paid before."""
    found = rows(statement)
    if not found:
        return {}
    first, last = min(r[0] for r in found), max(r[0] for r in found)
    start = last - RECENT + 1
    before = start - first
    out = {}
    for party in sorted({p for _, way, p, _ in found if way == "in"}) if before > 0 else []:
        weeks = {w for w, way, p, _ in found if way == "in" and p == party and w < start}
        now, was = _between(found, start, last, "in", party) / RECENT, _between(found, first, start - 1, "in", party) / before
        if len(weeks) >= REGULAR * before and now < FADING * was:
            out[party] = (round(now), round(was))
    return out


def season(history: Any, week: int, ahead: int = AHEAD) -> dict[str, int]:
    """What the same coming weeks did to the account a year ago: the most it drew on top, how soon, and what came back."""
    found = rows(history)
    first = week - YEAR
    if not found or min(r[0] for r in found) > first or max(r[0] for r in found) < first + ahead - 1:
        return {}
    run, course = 0, []
    for w in range(first, first + ahead):
        run += _between(found, w, w, "out") - _between(found, w, w, "in")
        course.append(run)
    most = max(course)
    if most <= 0:
        return {"most_extra_drawn": 0}
    at = course.index(most)
    starts = next(i for i, n in enumerate(course) if n * 10 >= most)  # smaller sums before it are ordinary trade
    return {"most_extra_drawn": most, "starts_in_weeks": starts, "extra_drawn_in_the_next_4_weeks": max(0, *course[:RECENT]), "reached_in_weeks": at + 1, "came_back_within_these_weeks": most - min(course[at:])}


def slowed_before(history: Any, party: str) -> str:
    """Whether a payer that is slow now was slow earlier in the year, and came back."""
    found = rows(history)
    if not found:
        return ""
    first, last = min(r[0] for r in found), max(r[0] for r in found)
    paid = [_between(found, w, w + RECENT - 1, "in", party) for w in range(first, last - RECENT + 2, RECENT)]
    usual = sorted(paid)[len(paid) // 2] if paid else 0
    if len(paid) < 4 or usual <= 0:
        return ""
    low = [i for i, n in enumerate(paid) if n < usual / 2]
    back = [i for i in low if any(n >= FADING * usual for n in paid[i + 1:])]
    return (f"paid under half its usual in {len(low)} of {len(paid)} earlier four-week stretches, and came back after {len(back)}"
            if low else f"never paid under half its usual in {len(paid)} earlier four-week stretches")


def year(history: Any, statement: Any, week: int, drawn: int, waiting: int = 0) -> dict[str, Any]:
    """What a year of the account adds, and how much the borrower is likely to draw in the coming weeks."""
    out: dict[str, Any] = {}
    found = rows(history)
    if found:
        first, last = min(r[0] for r in found), max(r[0] for r in found)
        out["year_before_in_and_out"] = [f"{w} to {min(w + RECENT - 1, last)}: {_between(found, w, w + RECENT - 1, 'in')} in, {_between(found, w, w + RECENT - 1, 'out')} out"
                                         for w in range(first, last + 1, RECENT)]
        if slow := {p: s for p in fading(statement) if (s := slowed_before(history, p))}:
            out["slow_payers_earlier_in_the_year"] = slow
    if came := season(history, week):
        out["same_coming_weeks_a_year_ago"] = came
    recent = [r for r in rows(statement) if week - RECENT <= r[0] < week]
    pace = max(0, _between(recent, week - RECENT, week, "out") - _between(recent, week - RECENT, week, "in")) // RECENT
    out["likely_drawn_in_4_weeks_at_this_pace"] = drawn + waiting + pace * RECENT
    if came:
        out["likely_most_drawn_if_last_year_repeats"] = drawn + waiting + came["most_extra_drawn"]
    return out


LATE, WEAK = "late_rather_than_gone", "payer_weak_everywhere"


def links(statements: dict[str, Any], names: dict[str, str], trading: set[str], secured: dict[str, int] | None = None) -> dict[str, dict[str, list[str]]]:
    """Who pays whom among the bank's own borrowers, and whether a payer that fades here still pays the others.
    No analyst sees a borrower's id but its own, so others are called by the name its statement already shows."""
    ids = {n: i for i, n in names.items()}
    read = {b: rows(s) for b, s in statements.items()}
    span = {b: (min(r[0] for r in f), max(r[0] for r in f)) for b, f in read.items() if f}

    def pace(b: str, way: str, party: str) -> tuple[int, int]:
        first, last = span[b]
        start = last - RECENT + 1
        return round(_between(read[b], start, last, way, party) / RECENT), round(_between(read[b], first, start - 1, way, party) / max(start - first, 1))

    def tells(b: str, party: str, way: str) -> str:
        other, (now, was) = ids[party], pace(b, way, party)
        state = "" if other in trading else "; it has stopped trading or left"
        state += f"; the bank registered security on it in week {secured[other]}" if secured and other in secured else ""
        return f"{party}: {now} a week, was {was}{state}"

    out: dict[str, dict[str, list[str]]] = {}
    for b in span:
        buyers = sorted({p for _, way, p, _ in read[b] if way == "in" and p in ids and ids[p] != b})
        sellers = sorted({p for _, way, p, _ in read[b] if way == "out" and p in ids and ids[p] != b})
        elsewhere, fell, late, weak = [], 0, 0, 0
        for party, (now, was) in fading(statements[b]).items():
            if party in ids:
                continue
            seen = [pace(o, "in", party) for o in span if o != b and any(p == party and way == "in" for _, way, p, _ in read[o])]
            fell += was - now
            if not seen:
                state = "pays no other borrower of this bank, so nothing shows whether it is late or gone"
            elif any(n > 0 and n >= FADING * w for n, w in seen):
                state = "LATE HERE, STILL PAYING OTHERS"
                late += was - now
            else:
                weak += was - now
                state = "PAYS OTHERS LESS TOO" if any(n for n, _ in seen) else "HAS STOPPED PAYING OTHERS TOO"
            elsewhere.append(f"{party}: {state}. Here {now} a week, was {was}" + "".join(f"; another borrower {n}, was {w}" for n, w in seen))
        found = {"customers_who_also_borrow_here": [tells(b, p, "in") for p in buyers], "suppliers_who_also_borrow_here": [tells(b, p, "out") for p in sellers],
                 "fading_payers_and_our_other_borrowers": elsewhere}
        out[b] = {k: v for k, v in found.items() if v}
        if late * 2 > fell:
            out[b][LATE] = ["Most of the fall in receipts is a payer that still pays others. The account alone does not show that anything broke."]
        if weak * 2 > fell:
            out[b][WEAK] = ["Most of the fall in receipts is a payer that pays our other borrowers less too. Still paying a little is no sign that it will recover."]
    return out


def depended_on(statements: dict[str, Any], names: dict[str, str], trading: set[str]) -> set[str]:
    """Borrowers whose payments another one that still trades has been living on lately."""
    ids, found = {n: i for i, n in names.items()}, set()
    for b in trading & set(statements):
        listed = rows(statements[b])
        last = max((r[0] for r in listed), default=0)
        found |= {ids[p] for w, way, p, _ in listed if way == "in" and w > last - RECENT and ids.get(p, b) != b}
    return found
