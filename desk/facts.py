"""Plain arithmetic on a statement, so that no agent has to do it.

A row is "week|in or out|other party|amount". Nothing here knows a borrower, a sector or an amount of one
book: every comparison is between a statement's own last weeks and the weeks before them.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

RECENT = 4  # weeks compared with all the weeks before them
FADING = 0.7  # a payer now bringing less than this share of what it did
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
