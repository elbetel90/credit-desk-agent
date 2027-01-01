"""Every limit on what the desk may do, checked in code. No agent can argue its way past one.

The amounts come from the desk, already read out of its answer. What the gate does not know, it does
not allow.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Collection


@dataclass(frozen=True)
class Borrower:
    limit: int
    drawn: int
    group: str | None = None  # borrowers with the same owners; None: on its own
    stopped: bool = False  # it stopped trading: what it owes still uses funds, and nothing is moved
    secured: bool = False  # stock and vehicles are already registered
    need: int = 0  # the most it has needed lately: no limit is cut below it
    opening: int = 0  # its limit when the quarter opened: room taken from it may be given back up to here


@dataclass(frozen=True)
class Desk:
    funds: int
    borrowers: dict[str, Borrower]
    cap: int | None = None  # the central bank's limit for one borrower or group


@dataclass(frozen=True)
class Policy:
    small_step_pct: int = 10  # every number here is provisional, until CREDIT_POLICY.md is written
    early_increase_pct: int = 25  # a record shows the first signs of what the raise is for
    proven_increase_pct: int = 100  # a record proves it: up to what is needed, and never more than this in a week
    failing_chance: int = 60  # from here up, with a lasting cause, no unused room is left
    lost_chance: int = 80  # from here up, with a lasting cause and in two weeks running, security may be registered
    season_far_weeks: int = 5  # beyond the four weeks we look ahead: room for a season at least this far away may be lent on meanwhile, after all other idle room
    season_lent_pct: int = 50  # and only this share of it: it has to come back in time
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
    proof: str = "none"  # proven, early, cover (a sound business, short for a time) or none
    needed: int | None = None  # the limit that covers what it has to draw before its money comes back
    idle: bool = False  # room it does not need, taken to pay for another's raise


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


def most(old: Borrower, move: Limit, policy: Policy = Policy()) -> int:
    """The highest limit that what is known supports this week. The size of a raise follows its proof."""
    base = max(exposure(old.limit, old.drawn), old.opening if move.proof != "none" else 0)  # room lent to others does not make the next step smaller
    step = base * (100 + (policy.early_increase_pct if move.proof in ("early", "cover") else policy.small_step_pct)) // 100
    if move.proof == "proven" and move.needed:
        step = max(step, min(move.needed, base * (100 + policy.proven_increase_pct) // 100))
    back = old.opening if move.proof == "cover" or move.chance is not None and move.chance < policy.failing_chance else 0
    return max(step, back)


def fund(desk: Desk, moves: list[Limit], keep: dict[str, int], policy: Policy = Policy(),
         later: dict[str, int] | None = None) -> list[Limit]:
    """Pays for raises with room that others do not need, the idlest first and no more than is short. `keep` holds
    what each borrower must be left with; one that is not in it gives nothing. `later` holds a lower floor for room that
    is needed only months from now: it is taken last. A raise that cannot be paid for
    takes nothing from anyone, and the check after this refuses it."""
    limits = {n: b.limit for n, b in desk.borrowers.items()}
    # Only a cut that will be allowed frees anything.
    limits |= {m.borrower: m.limit for m in moves if m.borrower in limits and m.limit < limits[m.borrower]
               and not _refusal(desk, limits, m, policy, set())}
    raises = [m for m in moves if m.borrower in desk.borrowers and m.limit > desk.borrowers[m.borrower].limit]
    raised = {m.borrower for m in raises}
    used = sum(exposure(limits[n], b.drawn) for n, b in desk.borrowers.items())
    spare = {n: limits[n] - max(keep[n], b.drawn, b.need, 1) for n, b in desk.borrowers.items() if n in keep and n not in raised and not b.stopped}
    spare = {n: max(s, 0) for n, s in spare.items()}
    far = {n: max(0, limits[n] - max(floor, desk.borrowers[n].drawn, desk.borrowers[n].need, 1) - spare[n]) for n, floor in (later or {}).items() if n in spare}
    taken: dict[str, int] = {}
    for move in raises:
        b = desk.borrowers[move.borrower]
        short = used + exposure(move.limit, b.drawn) - exposure(b.limit, b.drawn) - desk.funds
        missing = short - sum(spare.values()) - sum(far.values())
        if missing > 0:
            # Half a lot buys nothing, but part of a cover or of a step still helps.
            if move.proof not in ("early", "cover") or move.limit - missing <= exposure(b.limit, b.drawn):
                continue
            moves = [replace(m, limit=m.limit - missing) if m is move else m for m in moves]
            move, short = replace(move, limit=move.limit - missing), short - missing
        used += exposure(move.limit, b.drawn) - exposure(b.limit, b.drawn)
        for pot, name in [(spare, n) for n in sorted(spare, key=lambda n: -spare[n])] + [(far, n) for n in sorted(far, key=lambda n: -far[n])]:
            take = min(short, pot[name])
            if take > 0:
                pot[name] -= take
                taken[name] = taken.get(name, 0) + take
                short -= take
                used -= take
    freed = [Limit(n, limits[n] - t, f"Room it does not need now, lent to another borrower. It keeps {limits[n] - t}.",
                   ("computed: what it draws, has needed lately and has coming",), idle=True) for n, t in taken.items()]
    return [m for m in moves if m.borrower not in taken] + freed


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
    if move.limit > old.limit and move.limit > most(old, move, policy):
        return "increase_too_large_for_its_proof"
    if move.limit < old.limit:
        # A borrower with nothing broken gives up only room it does not need, and only to pay for another's raise.
        if not move.idle and not (move.lasting and move.chance is not None and move.chance >= policy.failing_chance):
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
                   harsh_left: int | None = None, lost: Collection[str] = (), needed: Collection[str] = ()) -> tuple[list[Security], list[Refusal]]:
    """The last resort: the register is public, so it costs the borrower trade, and those who live on its payments.
    Only for one already judged lost, and not while another borrower depends on it. It is also a harsh step."""
    allowed, refused = [], []
    harsh_left = Policy().harsh_steps_per_4_weeks if harsh_left is None else harsh_left
    for move in moves:
        why = ("unknown_borrower" if move.borrower not in known else "already_secured" if move.borrower in secured
               else "not_judged_lost" if move.borrower not in lost else "others_depend_on_it" if move.borrower in needed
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
