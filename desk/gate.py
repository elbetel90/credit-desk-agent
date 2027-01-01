"""Every limit on what the desk may do, checked in code. No agent can argue its way past one.

The amounts come from the desk, already read out of its answer. What the gate does not know, it does
not allow.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Collection


@dataclass(frozen=True)
class Borrower:
    limit: int
    drawn: int
    group: str | None = None  # borrowers with the same owners; None: on its own
    stopped: bool = False  # it stopped trading: what it owes still uses funds, and nothing is moved
    secured: bool = False  # stock and vehicles are already registered
    need: int = 0  # the most it has needed lately: no limit is cut below it


@dataclass(frozen=True)
class Desk:
    funds: int
    borrowers: dict[str, Borrower]
    cap: int | None = None  # the central bank's limit for one borrower or group


@dataclass(frozen=True)
class Policy:
    max_increase_pct: int = 25  # every number here is provisional, until CREDIT_POLICY.md is written
    challenged_increase_pct: int = 50  # the challenger agreed and the borrower is not unsure
    failing_chance: int = 60  # from here up, with a lasting cause, no unused room is left
    unsure_chance: int = 20  # a chance of stopping from here up, or none at all, makes a borrower unsure
    unsure_increase_pct: int = 10
    visits_per_week: int = 2
    harsh_steps_per_4_weeks: int = 2  # the handbook trims the funds for each one after the second; provisional


@dataclass(frozen=True)
class Limit:
    borrower: str
    limit: int
    reason: str
    evidence: tuple[str, ...]  # the records the reason rests on
    challenged: bool = False  # the challenger agreed
    chance: int | None = None  # this week's chance of stopping
    lasting: bool = False  # this week's cause of trouble is a lasting one


@dataclass(frozen=True)
class Security:
    borrower: str
    reason: str
    evidence: tuple[str, ...]


Refusal = tuple[object, str]


def exposure(limit: int, drawn: int) -> int:
    """An open limit uses the limit, or the drawn amount where that is higher."""
    return max(limit, drawn)


def unsupported(move: Limit | Security) -> str | None:
    return "no_reason" if not move.reason.strip() else "no_evidence" if not move.evidence else None


def harsh(new: int, old: Borrower) -> bool:
    """Below what is drawn, and more than 3% under the old limit (the desk's handbook, as the brief quotes it)."""
    return new < old.drawn and new * 100 < old.limit * 97


def check_limits(desk: Desk, moves: list[Limit], policy: Policy = Policy(),
                 harsh_left: int | None = None) -> tuple[list[Limit], list[Refusal]]:
    """The moves that may be made, and those refused with why.

    Reductions come first because they free funds. Increases keep the order given, which is their
    priority: when the funds run out, the later ones are refused.
    """
    allowed, refused = [], []
    harsh_left = policy.harsh_steps_per_4_weeks if harsh_left is None else harsh_left
    now = {name: b.limit for name, b in desk.borrowers.items()}
    seen: set[str] = set()
    for move in sorted(moves, key=lambda m: m.limit > now.get(m.borrower, 0)):
        why = _refusal(desk, now, move, policy, seen)
        cut = not why and harsh(move.limit, desk.borrowers[move.borrower])
        if cut and harsh_left <= 0:
            why = "no_harsh_step_left"
        if why:
            refused.append((move, why))
        else:
            now[move.borrower] = move.limit
            allowed.append(move)
            harsh_left -= cut
        seen.add(move.borrower)
    return allowed, refused


def _refusal(desk: Desk, now: dict[str, int], move: Limit, policy: Policy, seen: set[str]) -> str | None:
    old = desk.borrowers.get(move.borrower)
    if old is None:
        return "unknown_borrower"
    if old.stopped:
        return "stopped_trading"
    if move.borrower in seen:
        return "second_move_this_week"
    if type(move.limit) is not int or move.limit < 0:
        return "not_an_amount"
    if why := unsupported(move):
        return why
    if harsh(move.limit, old) and not move.challenged:
        return "harsh_step_not_challenged"
    unsure = move.chance is None or move.chance >= policy.unsure_chance
    most = policy.challenged_increase_pct if move.challenged and not unsure else policy.max_increase_pct
    if move.limit * 100 > old.limit * (100 + most):
        return "increase_too_large"
    if unsure and move.limit * 100 > old.limit * (100 + policy.unsure_increase_pct):
        return "step_too_large_while_unsure"
    if move.limit < old.limit:
        # Being short of funds stops increases. It is no reason to take room from a borrower with nothing broken.
        if not (move.lasting and move.chance is not None and move.chance >= policy.failing_chance):
            return "cut_without_a_lasting_cause"
        if move.limit < old.need:
            return "below_what_it_recently_needed"
    if exposure(move.limit, old.drawn) <= exposure(old.limit, old.drawn):
        return None  # takes no more of the funds, so it is allowed even when the desk is already over
    used = {name: exposure(now[name], b.drawn) for name, b in desk.borrowers.items()}
    used[move.borrower] = exposure(move.limit, old.drawn)
    if sum(used.values()) > desk.funds:
        return "over_funds"
    if desk.cap is None:
        return "central_bank_limit_unknown"
    together = [n for n, b in desk.borrowers.items() if n == move.borrower or old.group and b.group == old.group]
    return "over_central_bank_limit" if sum(used[n] for n in together) > desk.cap else None


def trim_groups(desk: Desk, moves: list[Limit]) -> list[Limit]:
    """Where a borrower or group uses more than the central bank's limit, as drawn amounts can make it,
    unused room is taken back, the likeliest to stop first. This is never a harsh step: nothing goes below drawn."""
    if desk.cap is None:
        return moves
    final = {m.borrower: m for m in moves}
    limits = {n: final[n].limit if n in final else b.limit for n, b in desk.borrowers.items()}
    together: dict[str, list[str]] = {}
    for name, b in desk.borrowers.items():
        together.setdefault(b.group or name, []).append(name)
    for names in together.values():
        over = sum(exposure(limits[n], desk.borrowers[n].drawn) for n in names) - desk.cap
        for name in sorted(names, key=lambda n: -((final[n].chance or 0) if n in final else 0)):
            b = desk.borrowers[name]
            take = min(over, limits[name] - max(b.drawn, 1))  # a limit of 0 cannot be opened again
            if take > 0 and not b.stopped:
                limits[name] -= take
                over -= take
                final[name] = Limit(name, limits[name], "Unused room taken back: over the central bank's limit",
                                    ("desk: limits and drawn amounts",), chance=final[name].chance if name in final else None)
    return sorted(final.values(), key=lambda m: m.limit > desk.borrowers[m.borrower].limit)  # reductions first


def check_security(known: Collection[str], moves: list[Security], secured: Collection[str] = (),
                   harsh_left: int | None = None) -> tuple[list[Security], list[Refusal]]:
    """The handbook counts registering security as a harsh step, so it spends from the same allowance."""
    allowed, refused = [], []
    harsh_left = Policy().harsh_steps_per_4_weeks if harsh_left is None else harsh_left
    for move in moves:
        why = ("unknown_borrower" if move.borrower not in known else "already_secured" if move.borrower in secured
               else unsupported(move) or (None if len(allowed) < harsh_left else "no_harsh_step_left"))
        refused.append((move, why)) if why else allowed.append(move)
    return allowed, refused


def check_visits(known: Collection[str], borrowers: list[str], policy: Policy = Policy()) -> tuple[list[str], list[Refusal]]:
    allowed, refused = [], []
    for name in borrowers:
        if name not in known or name in allowed:
            refused.append((name, "unknown_borrower" if name not in known else "already_visiting"))
        elif len(allowed) >= policy.visits_per_week:
            refused.append((name, "no_visit_left"))
        else:
            allowed.append(name)
    return allowed, refused


def check_outlook(desk: Desk, chances: dict[str, int]) -> tuple[dict[str, int], list[Refusal]]:
    """Chances in percent. A borrower with none is reported, so that it is not left out unnoticed."""
    allowed = {n: c for n, c in chances.items() if n in desk.borrowers and type(c) is int and 0 <= c <= 100}
    refused: list[Refusal] = [(n, "not_a_percentage_or_unknown_borrower") for n in chances if n not in allowed]
    refused += [(n, "no_chance_given") for n in desk.borrowers if n not in chances]
    return allowed, refused
