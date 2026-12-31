"""One week on the desk, start to end: read, judge, divide, challenge, check, write, remember.

How the desk's answers are laid out is not known before the first run. Two functions carry that knowledge:
`figures` reads funds, limits and drawn amounts, and `outlook_args` shapes the outlook. While `figures`
returns None, the week is read and judged, and no limit or security is changed.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Any, Callable

from . import agents, gate
from .actor import LIMIT, OUTLOOK, SECURITY, VISIT, Actor
from .llm import Model
from .memory import Memory
from .reader import Reader, Week

OUTLOOK_WEEKS = (2, 6, 10)
LAST_WEEK = 13  # a tick after it says the book has been valued
RISKY_INCREASE_PCT, WEAK_CHANCE = 10, 30
JUMP = 15  # provisional: points of chance gained in a week that raise a warning


@dataclass
class Shapes:
    figures: Callable[[Any], gate.Desk | None] = lambda body: None
    outlook_args: Callable[[dict[str, int]], dict[str, Any] | None] = lambda chances: None


def run_week(number: int, reader: Reader, actor: Actor, memory: Memory, model: Model, shapes: Shapes,
             policy: gate.Policy = gate.Policy(), lessons: str = "") -> bool:
    """False when the desk could not be read, so that the week is tried again."""
    reader.open()
    if number > LAST_WEEK:  # only to record who stopped trading; there is nothing left to decide
        return reader.call(number, "credit_read_desk")[1]
    week = reader.read_week(number)
    if "desk" in week.missing:
        return False
    desk = shapes.figures(week.desk)
    judgements = _judge(week, list(week.files | week.statements), memory, model, lessons, {})
    plan = _allocate(week, judgements, model, lessons)
    known = set(week.files) | set(week.statements) | set(desk.borrowers if desk else ())
    if plan.get("visits"):  # a visit or security uses no funds, so it needs only to know the borrower
        seen = _visit(number, known, plan["visits"], actor, memory, policy)
        if seen:
            judgements |= _judge(week, list(seen), memory, model, lessons, seen)
            plan = _allocate(week, judgements, model, lessons)
    _secure(week, known, plan, actor)
    if desk:
        _set_limits(week, desk, plan, judgements, actor, model, policy)
    if number in OUTLOOK_WEEKS:
        _outlook(number, desk, judgements, actor, shapes)
    return True


def _judge(week: Week, names: list[str], memory: Memory, model: Model, lessons: str, visits: dict[str, Any]) -> dict[str, Any]:
    """One analyst for each borrower, side by side. Without a new judgement the last one stands."""
    def one(name: str) -> tuple[str, Any]:
        before = memory.record(name)
        found = agents.analyse(model, name, week.files.get(name), week.statements.get(name), visits.get(name),
                               before, week.pages.get("handbook"), lessons)
        if found:
            warnings = _warnings(before, found, week.number)
            found = {**found, "warning": "; ".join(warnings)} if warnings else found
            if warnings:
                memory.note(week.number, "warning", {"borrower": name}, found["warning"])
            memory.keep(name, week.number, found)
        return name, found or before

    with ThreadPoolExecutor(max_workers=5) as pool:
        return {name: found for name, found in pool.map(one, sorted(names)) if found}


def _warnings(before: dict[str, Any] | None, now: dict[str, Any], week: int) -> list[str]:
    """What suggests that last week's judgement was wrong."""
    if not before or before["week"] > week:
        return []
    found = []
    rise = now["chance_of_stopping"] - before["chance_of_stopping"]
    if rise >= JUMP:
        found.append(f"chance of stopping up {rise} points")
    if now.get("reversal_happened") is True:
        found.append(f"happened: {before.get('would_change_if', 'what would reverse the last view')}")
    return found


def _allocate(week: Week, judgements: dict[str, Any], model: Model, lessons: str) -> dict[str, Any]:
    if not judgements:
        return {}
    return agents.allocate(model, week.desk, judgements, week.pages.get("market"), lessons) or {}


def _visit(number: int, known: set[str], wanted: list[str], actor: Actor, memory: Memory, policy: gate.Policy) -> dict[str, Any]:
    made = actor.made(number, VISIT)  # visits already sent this week, so that a restart cannot add more
    allowed, refused = gate.check_visits(known, [n for n in wanted if n not in made],
                                         gate.Policy(policy.max_increase_pct, policy.visits_per_week - len(made)))
    for name, why in refused:
        actor.refusal(number, VISIT, name, why)
    for name in allowed:
        actor.write(number, VISIT, {"borrower": name}, name)
    return actor.made(number, VISIT)


def _write(number: int, tool: str, move: gate.Limit | gate.Security, actor: Actor) -> None:
    args = {"borrower": move.borrower, "reason": move.reason}
    if isinstance(move, gate.Limit):
        args["limit"] = move.limit
    actor.decision(number, tool, asdict(move), actor.write(number, tool, args, move.borrower))


def _read(week: Week, borrower: str, actor: Actor) -> set[str]:
    """The kinds of record that were read about a borrower this week."""
    read = {"desk"} | {page.replace("-", "") for page in week.pages}
    read |= {kind for kind, records in (("file", week.files), ("statement", week.statements), ("visit", actor.made(week.number, VISIT))) if borrower in records}
    return read


def _secure(week: Week, known: set[str], plan: dict[str, Any], actor: Actor) -> None:
    number = week.number
    moves = [gate.Security(i["borrower"], i["reason"], tuple(map(str, i["evidence"]))) for i in plan.get("security", [])]
    allowed, refused = gate.check_security(known, [m for m in moves if agents.cites_read(list(m.evidence), _read(week, m.borrower, actor))])
    refused += [(m, "evidence_names_no_record_we_read") for m in moves if not agents.cites_read(list(m.evidence), _read(week, m.borrower, actor))]
    for move, why in refused:
        actor.refusal(number, SECURITY, asdict(move), why)
    for move in allowed:
        _write(number, SECURITY, move, actor)


def _set_limits(week: Week, desk: gate.Desk, plan: dict[str, Any], judgements: dict[str, Any], actor: Actor, model: Model, policy: gate.Policy) -> None:
    moves = []
    for item in plan.get("limits", []):
        name, new = item["borrower"], item["limit"]
        old = desk.borrowers.get(name)
        agreed = False
        if old:
            judged = judgements.get(name, {})
            risky = new * 100 > old.limit * (100 + RISKY_INCREASE_PCT) or new > old.limit and (
                judged.get("chance_of_stopping", 100) >= WEAK_CHANCE or "warning" in judged)
            if risky or gate.harsh(new, old):
                said = agents.challenge(model, name, old.limit, new, judgements.get(name), week.statements.get(name), week.pages.get("closed-files"))
                agreed = bool(said and said["agree"])
                if not agreed:
                    actor.refusal(week.number, LIMIT, item, f"challenger: {said['why'] if said and 'why' in said else 'no answer'}")
                    continue
        move = gate.Limit(name, new, item["reason"], tuple(map(str, item["evidence"])), agreed,
                          judgements.get(name, {}).get("chance_of_stopping"))
        if not agents.cites_read(item["evidence"], _read(week, name, actor)):
            actor.refusal(week.number, LIMIT, asdict(move), "evidence_names_no_record_we_read")
            continue
        moves.append(move)
    allowed, refused = gate.check_limits(desk, moves, policy)
    for move, why in refused:
        actor.refusal(week.number, LIMIT, asdict(move), why)
    # Every borrower gets a limit every week: where no move passed, the one in force is set again.
    moved = {move.borrower for move in allowed}
    for name, old in desk.borrowers.items():
        if name not in moved:
            verdict = judgements.get(name, {}).get("verdict") or "no judgement this week"
            allowed.append(gate.Limit(name, old.limit, f"Held: {verdict}", tuple(map(str, judgements.get(name, {}).get("evidence") or ["desk figures"]))))
    for move in allowed:
        _write(week.number, LIMIT, move, actor)


def _outlook(number: int, desk: gate.Desk | None, judgements: dict[str, Any], actor: Actor, shapes: Shapes) -> None:
    chances = {name: j["chance_of_stopping"] for name, j in judgements.items()}
    if desk:
        chances, refused = gate.check_outlook(desk, chances)
        for name, why in refused:
            actor.refusal(number, OUTLOOK, name, why)
    args = shapes.outlook_args(chances) if chances else None
    if args is None:
        actor.refusal(number, OUTLOOK, chances, "not_filed: no chances, or the outlook's shape is not known yet")
    else:
        actor.write(number, OUTLOOK, args)
