"""Which class each borrower is in: a label for the agents and the records.

The question is a credit officer's: what will repay this loan? The signs on the account (desk/diagnosis.py) answer it. The class sets
no limit: as bounds on the plan the classes cost about 1,100 a book on 24 invented books. Nothing here knows a borrower, a sector or an amount.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .diagnosis import GONE, LATE, SPAN, UNSEEN, WEAK
from .forecast import LATEST, Account

HEALTHY, SEASONAL, WAITING, SLOW, TESTING, REBUILDING, DEPENDENT, FAILING, UNCLEAR = (
    "healthy", "seasonal", "waiting", "shrinking slowly", "testing", "rebuilding", "dependent", "failing", "unclear")
# Provisional, from the closed files and checked against the saved practice runs:
MAIN = 0.2  # a payer is a main one from this part of the receipts
EMPTY = 0.25  # this part of the receipts going round means that the trade itself is small
BLEEDS = 0.03  # of the opening limit, lost each week: no limit holds that for a quarter
LEANS = 0.4  # part of the receipts that comes from borrowers who are themselves in trouble


@dataclass(frozen=True)
class Standing:
    kind: str
    why: str

    def told(self) -> str:
        return f"{self.kind}: {self.why}"


def loses(a: Account) -> float:
    """What its everyday trade costs each week. Goods bought in whole lots are left out: they are sold again."""
    s = a.signs
    out = sum(f.level for p, f in s.costs.items() if p not in s.whole)
    return out - sum(f.level for f in s.pays.values()) - sum(x.now for x in s.slowed.values())


def sort(accounts: dict[str, Account], names: dict[str, str], week: int, judged: dict[str, Any] | None = None) -> dict[str, Standing]:
    live = {n: a for n, a in accounts.items() if not a.stopped}
    found = {n: _alone(a, week, (judged or {}).get(n) or {}) for n, a in live.items()}
    ids = {name: n for n, name in names.items()}
    for n, a in live.items():
        paid = {ids[p]: f.level for p, f in a.signs.pays.items() if p in ids and ids[p] != n}
        receipts = sum(f.level for f in a.signs.pays.values()) + sum(x.now for x in a.signs.slowed.values())
        weak = [m for m in paid if m not in live or found[m][0] not in (HEALTHY, SEASONAL)]
        if receipts and sum(paid[m] for m in weak) >= LEANS * receipts and found[n][0] in (HEALTHY, SLOW, UNCLEAR):
            found[n] = DEPENDENT, f"{sum(paid[m] for m in weak) / receipts:.0%} of its receipts come from borrowers in trouble ({', '.join(sorted(weak))})"
    return {n: Standing(kind, why) for n, (kind, why) in found.items()}


def _alone(a: Account, week: int, judged: dict[str, Any]) -> tuple[str, str]:
    """The class that its own account shows. A record outside the account can only settle what the account leaves open."""
    s = a.signs
    round_trip = sum(s.round_trip.values())
    if round_trip > EMPTY:
        return FAILING, f"{round_trip:.0%} of its receipts only go round"
    usual = sum(f.level for f in s.pays.values()) + sum(x.usual for x in s.slowed.values())
    main = [(p, x) for p, x in s.slowed.items() if x.usual >= MAIN * usual]
    if main:
        payer, x = max(main, key=lambda i: i[1].usual)
        if x.kind == LATE and week <= x.since + LATEST:
            if judged.get("broke_outside"):
                return FAILING, f"{payer} still pays others, but a record shows that it will not pay here: {judged.get('what_broke')}"
            return WAITING, f"{payer} broke off and still pays our other borrowers"
        if x.kind == LATE:
            return UNCLEAR, f"{payer} is later than any payer we know that came back"
        if x.kind in (GONE, WEAK):
            return FAILING, f"{payer} broke off and has cut what it pays our other borrowers too" if x.kind == WEAK else f"{payer} pays nobody we can see"
        if x.kind == UNSEEN:
            return (FAILING, f"{payer} broke off, and a record shows why") if judged.get("broke_outside") else (UNCLEAR, f"{payer} broke off, and no other account shows whether it still pays")
    fades = s.leaving or s.shrinking or any(f.slope * SPAN < -0.1 * f.level for f in s.pays.values())
    each = loses(a)
    if a.venture:
        if a.works > 0.5:
            return REBUILDING, "it lost a main customer, and its account shows the new trade that the first step paid for"
        return TESTING, "it lost a main customer and asks for money to build new trade" + ("; the first step was paid, and its account has to show it" if a.tried else "")
    if fades and each > BLEEDS * a.opening:
        return FAILING, f"its custom shrinks and it loses {each:.0f} a week"
    if s.lots:
        return SEASONAL, "its buyer has paid towards the lots" if a.committed else "it buys lots in season, and no buyer has paid towards them"
    if s.season:
        back = sum(s.sales.values()) >= 0.8 * sum(s.season.values())
        return SEASONAL, "last year's season paid for itself" if back else "it buys for a season, and last year's did not pay for it"
    if fades:
        return SLOW, f"its custom shrinks, and it loses {max(each, 0):.0f} a week"
    return HEALTHY, "its customers pay and nothing broke"
