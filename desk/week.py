"""One week on the desk, start to end: read, judge, divide, challenge, check, write, remember.

Two functions carry what we know of the desk's answers: `figures` reads funds, limits and drawn amounts,
and `outlook_args` shapes the outlook. While `figures` returns None, the week is read and judged, and no
limit or security is changed.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from typing import Any, Callable

from . import agents, classes, diagnosis, gate
from .actor import LIMIT, OUTLOOK, SECURITY, VISIT, Actor
from .facts import LATE, RECENT, WEAK, depended_on, facts, links, recent_need, year
from .facts import rows as entries
from .forecast import LOT_ROOM, REPLACED_AFTER, Account, account
from .llm import Model
from .memory import Memory
from .plan import Plan, Planner
from .reader import Reader, Week

OUTLOOK_WEEKS = (2, 6, 10)
LAST_WEEK = 13  # a tick after it says the book has been valued
RISKY_INCREASE_PCT, WEAK_CHANCE = 10, 30
CUSHION_PCT = 5  # provisional: added to what it has to draw, so that a whole lot does not miss by a little
LEFT_PCT = 20  # provisional: a customer that leaves has to have been this part of the receipts before new trade is paid for
LIKELY_LOST = 50  # chance in a hundred of stopping, as planned, from which the allocator gives no more than the plan does
JUMP = 15  # provisional: points of chance gained in a week that raise a warning


def desk_figures(body: Any) -> gate.Desk | None:
    """The desk page as amounts for the gate. None when any of it is missing: a guess could move money."""
    try:
        borrowers = {b["id"]: gate.Borrower(limit=_amount(b["limit"]), drawn=_amount(b["drawn"]), group=b.get("group") or None,
                                            stopped=b["status"] != "trading", secured=b["security"] != "none")
                     for b in body["borrowers"]}
        return gate.Desk(_amount(body["funds"]), borrowers, _amount(body["one_borrower_or_group_limit"])) if borrowers else None
    except (KeyError, TypeError, ValueError):
        return None


def _amount(value: Any) -> int:
    if type(value) is not int:
        raise ValueError("not an amount")
    return value


def rows(body: Any) -> dict[str, Any]:
    """The desk page's line for each borrower, as the desk wrote it."""
    listed = body.get("borrowers") if isinstance(body, dict) else None
    return {b["id"]: b for b in listed or [] if isinstance(b, dict) and "id" in b}


@dataclass
class Shapes:
    figures: Callable[[Any], gate.Desk | None] = desk_figures
    outlook_args: Callable[[dict[str, int]], dict[str, Any] | None] = lambda chances: {"chances": chances}


def run_week(number: int, reader: Reader, actor: Actor, memory: Memory, model: Model, shapes: Shapes,
             policy: gate.Policy = gate.Policy(), lessons: str = "", clock: tuple[float | None, float | None] = (None, None)) -> bool:
    """False when the desk could not be read, so that the week is tried again. `clock`: when the week began and how many seconds it lasts."""
    agents.week_begins(*clock)
    reader.open()
    if number > LAST_WEEK:  # only to record who stopped trading; there is nothing left to decide
        reader.call(number, "credit_read_desk")
        return True  # an ended run refuses this, and trying again would only hold up the next run
    week = reader.read_week(number)
    if "desk" in week.missing:
        return False
    desk = shapes.figures(week.desk)
    stopped = {n for n, b in desk.borrowers.items() if b.stopped} if desk else set()
    if desk:
        desk = _with_need(desk, week, _opening(memory, shapes))
    left = policy.harsh_steps_per_4_weeks - _harsh_steps(memory, number)
    computed = {n: facts(s, *((b.limit, b.drawn) if (b := desk and desk.borrowers.get(n)) else ()))
                for n, s in week.statements.items() if n not in stopped}
    if desk:
        for name in computed:
            if name in desk.borrowers:
                computed[name]["most_needed_lately"] = desk.borrowers[name].need
        _see_further(week, desk, computed, memory)
    signs = _signs(week, computed)
    judgements = _judge(week, list(set(week.files | week.statements) - stopped), memory, model, lessons, actor.visits(number), computed)
    known = (set(week.files) | set(week.statements) | set(desk.borrowers if desk else ())) - stopped
    # A visit uses no funds, so it needs only to know the borrower. The riskiest are seen first.
    seen = _visit(number, known, _to_visit(number, judgements, actor, _undecided(week, desk, judgements, signs), {n for n, s in signs.items() if s.slowed}), actor, memory, policy)
    if seen:
        judgements |= _judge(week, list(seen), memory, model, lessons, actor.visits(number), computed)
    judgements = _with_proof(week, desk, judgements, actor, computed)
    _confirm(week, judgements, memory, actor, policy, computed)
    planner, ahead = _plan(week, desk, judgements, computed, signs, memory)
    plan = _allocate(week, judgements, model, lessons, left, computed, actor.visits(number))
    _secure(week, known, desk, plan, actor, memory, left, judgements, planner, ahead)
    if desk:
        left = policy.harsh_steps_per_4_weeks - _harsh_steps(memory, number)
        _set_limits(week, desk, plan, judgements, actor, memory, model, policy, left, computed, planner, ahead)
    if number in OUTLOOK_WEEKS:
        gone = {n for n, r in rows(week.desk).items() if not str(r.get("status", "")).startswith("stopped")} & stopped
        _outlook(number, desk, judgements, actor, shapes, ahead, gone)
    return True


def _signs(week: Week, computed: dict[str, Any]) -> dict[str, diagnosis.Signs]:
    """What kind of trouble each account shows, told to the agents in words."""
    others, in_lots = set(_names(week).values()), diagnosis.whole_lots(week.pages.get("handbook"))
    signs = {n: diagnosis.read(s, week.history.get(n), week.number, others, in_lots) for n, s in week.statements.items()}
    diagnosis.tell_apart(signs, week.statements, week.number)
    for name, found in signs.items():
        if name in computed and (told := found.told()):
            computed[name]["kind_of_trouble"] = told
    return signs


def _plan(week: Week, desk: gate.Desk | None, judgements: dict[str, Any], computed: dict[str, Any], signs: dict[str, diagnosis.Signs],
          memory: Memory) -> tuple[Planner | None, Plan | None]:
    """The plan for the whole book, from the signs, what the analysts made of them and what the officers saw. The allocator is
    shown each borrower's part in it, and has to beat it to change it."""
    lines = rows(week.desk)
    if not desk or not week.statements:
        return None, None
    diagnosis.tell_apart(signs, week.statements, week.number, judgements)
    words, dearer = diagnosis.prices(week.pages.get("market"), week.number)
    ended, tries = _ended(memory), _tries(memory)
    names = _names(week)
    for name, found in signs.items():
        diagnosis.sold_elsewhere(found, week.statements.get(name), week.number, {names[n]: at for n, at in ended.items() if n in names}, set(names.values()), REPLACED_AFTER - 1)
    accounts = {}
    for name, b in desk.borrowers.items():
        file, judged = week.files.get(name), judgements.get(name) or {}
        worth, asks = ((file.get(k) if type(file.get(k)) is int else 0) for k in ("valued_last_year", "asks_for")) if isinstance(file, dict) else (0, 0)
        a = account(lines.get(name, {}) | {"limit": b.limit, "drawn": b.drawn}, b.opening, worth, signs.get(name, diagnosis.Signs()), judged,
                    max(week.number - ended.get(name, week.number), 0))
        if any(words & set(p.lower().split()) for p in a.signs.whole):
            a.dearer = dearer
        a.asked = asks if isinstance(file, dict) and type(file.get("asks_for")) is int else None
        draws = judged.get("has_to_draw")
        if a.committed and not a.signs.year and not a.signs.lots and type(draws) is int and draws > 0:  # proven, and no year before shows when
            a.signs.lots = {week.number: draws / LOT_ROOM}
        _new_trade(a, asks, judged, tries.get(name, []), week.number, week.statements.get(name), week.history.get(name))
        accounts[name] = a
    standings = classes.sort(accounts, _names(week), week.number, judgements)
    memory.note(week.number, "classes", {n: x.kind for n, x in standings.items()}, {n: x.why for n, x in standings.items()})
    for name, its in standings.items():
        if name in computed:
            computed[name]["class"] = its.told()
    planner = Planner(accounts, _names(week), week.number, desk.funds, desk.cap)
    if not planner.live:
        return None, None
    plan = planner.best()
    memory.note(week.number, "plan", {"limits": plan.limits, "ceilings": {n: round(c) for n, c in plan.caps.items()}, "first_served": plan.order},
                {"worth": round(plan.value), "worth_if_nothing_changes": round(plan.still), "stops_pct": plan.stops, "stops_if_nothing_changes_pct": plan.stops_still})
    for name, limit in plan.limits.items():
        if name in computed:
            old = desk.borrowers[name].limit
            computed[name]["plan_for_the_whole_book"] = (
                f"{'raise' if limit > old else 'take back room' if limit < old else 'hold'}: limit {limit} this week, later up to {plan.caps[name]:.0f}. It stops before the valuation in "
                f"{plan.stops_still[name]} of 100 outcomes if nothing changes, and in {plan.stops[name]} as planned")
    return planner, plan


def _ended(memory: Memory) -> dict[str, int]:
    """The week in which each borrower that stopped was first seen so."""
    found: dict[str, int] = {}
    for r in memory.journal():
        if r["tool"] == "credit_read_desk" and r["ok"]:
            for name, b in rows(r["body"]).items():
                if b.get("status", "trading") != "trading":
                    found.setdefault(name, r["week"])
    return found


def _tries(memory: Memory) -> dict[str, list[int]]:
    """The weeks in which a step was paid towards each borrower's new trade."""
    found: dict[str, list[int]] = {}
    for r in memory.journal():
        if r["tool"] == "step" and r["week"] not in found.setdefault(r["args"]["borrower"], []):
            found[r["args"]["borrower"]].append(r["week"])
    return found


def _new_trade(a: Account, asks: int, judged: dict[str, Any], tries: list[int], week: int, statement: Any = None, history: Any = None) -> None:
    """One that loses a main customer and asks for money to build new trade gets a small first step. What its account shows of
    that step decides about the next: one in two such stories was true (closed files 2 and 3)."""
    if tries and diagnosis.spent_on(statement, tries[0], week, history):
        a.paid, a.sells = diagnosis.new_trade(a.signs, statement, tries[0], week, history)
        before = {p for w, way, p, _ in diagnosis.rows(history) + diagnosis.rows(statement) if way == "in" and w < tries[0]}
        a.counted, a.works = any(p not in before for p in a.signs.pays), 0.9
    lost = sum(was for _, was in a.signs.leaving.values())
    trade = sum(f.level for f in a.signs.pays.values()) + lost
    if asks <= a.limit or a.signs.round_trip or a.signs.lots or lost * 100 < LEFT_PCT * trade:
        return
    a.asks, a.venture, a.tried = asks, asks - a.limit, bool(tries)
    if tries:
        went = diagnosis.spent_on(statement, tries[0], week, history)
        shown = went if went is not None else False
        if went is False or not shown and week >= tries[-1] + 2:  # its account had the time to show new trade, and did not
            a.asks = a.venture = 0
            return
        a.works = 0.9 if shown else 0.5
        a.wait = week if shown else tries[-1] + 2


def _names(week: Week) -> dict[str, str]:
    return {n: r["name"] for n, r in rows(week.desk).items() if r.get("name")}


def _see_further(week: Week, desk: gate.Desk, computed: dict[str, Any], memory: Memory) -> None:
    """Adds what one statement of a few weeks cannot show: the year before, the other borrowers, and what our own acts did."""
    secured = {r["args"]["borrower"]: r["week"] for r in memory.journal() if r["tool"] == SECURITY and r["ok"]}
    tied = links(week.statements, _names(week), {n for n, b in desk.borrowers.items() if not b.stopped}, secured)
    for name, found in computed.items():
        if b := desk.borrowers.get(name):
            waiting = rows(week.desk).get(name, {}).get("suppliers_waiting")
            found |= year(week.history.get(name), week.statements[name], week.number, b.drawn, waiting if type(waiting) is int else 0)
            found |= tied.get(name, {})
            came = found.get("same_coming_weeks_a_year_ago", {})
            if any(re.search(r"came back after [1-9]", s) for s in found.get("slow_payers_earlier_in_the_year", {}).values()) or (
                    0 < came.get("most_extra_drawn", 0) <= 2 * came.get("came_back_within_these_weeks", 0)):
                found.pop(WEAK, None)  # a year of the account says that it does recover
            if did := _what_we_did(name, week, memory):
                found["what_the_bank_did_and_what_followed"] = did


def _what_we_did(name: str, week: Week, memory: Memory) -> list[str]:
    """Each change we made to one borrower, with its weekly receipts before and since."""
    found, limit, listed = [], None, entries(week.statements.get(name))
    weekly = lambda first, last: round(sum(a for w, way, _, a in listed if way == "in" and first <= w <= last) / (last - first + 1))
    for r in memory.journal():
        if not r["ok"] or r["week"] >= week.number:
            continue
        said = None
        if r["tool"] == "credit_read_desk" and limit is None:
            limit = rows(r["body"]).get(name, {}).get("limit")
        elif r["tool"] == LIMIT and r["args"].get("borrower") == name:
            said, limit = f"limit {limit} to {r['args']['limit']}" if limit not in (None, r["args"]["limit"]) else None, r["args"]["limit"]
        elif r["tool"] == SECURITY and r["args"].get("borrower") == name:
            said = "security registered"
        if said:
            at = r["week"]
            found.append(f"week {at}: {said}; receipts {weekly(at - RECENT, at - 1)} a week before, {weekly(at, week.number - 1)} since")
    return found[-4:]


def _confirm(week: Week, judgements: dict[str, Any], memory: Memory, actor: Actor, policy: gate.Policy, computed: dict[str, Any]) -> None:
    """One reading is not enough to act against a borrower, and nor is a payer that is late here and still pays others:
    then something outside the account has to show what broke. "failing": said two weeks running, or after the officer went.
    "lost": nearly certain, and said two weeks running."""
    number = week.number
    seen = actor.visits(number)
    for name, j in judgements.items():
        last = memory.record(name, before=number) or {}
        bad = lambda said, floor: said.get("cause") == "lasting" and said.get("chance_of_stopping", 0) >= floor
        named = set(re.findall(r"\b(?:visit|market|file)\b", str(j.get("what_broke") or "").lower()))
        unproven = LATE in computed.get(name, {}) and not (named and agents.cites_read([str(j["what_broke"])], _read(week, name, actor)))
        j["broke_outside"] = bool(named) and j.get("cause") == "lasting" and agents.cites_read([str(j["what_broke"])], _read(week, name, actor))
        j["failing"] = not unproven and bad(j, policy.failing_chance) and (name in seen or bad(last, policy.failing_chance))
        j["lost"] = not unproven and bad(j, policy.lost_chance) and bad(last, policy.lost_chance)


def _judge(week: Week, names: list[str], memory: Memory, model: Model, lessons: str, visits: dict[str, Any],
           computed: dict[str, Any]) -> dict[str, Any]:
    """One analyst for each borrower, side by side. Without a new judgement the last one stands."""
    def one(name: str) -> tuple[str, Any]:
        before = memory.record(name)
        found = agents.analyse(model, name, week.files.get(name), week.statements.get(name), visits.get(name),
                               agents.brief(before), week.pages.get("handbook"), lessons, rows(week.desk).get(name), computed.get(name),
                               week.pages.get("closed-files"), week.pages.get("market"))
        if found:
            warnings = _warnings(before, found, week.number)
            found = {**found, "warning": "; ".join(warnings)} if warnings else found
            if warnings:
                memory.note(week.number, "warning", {"borrower": name}, found["warning"])
            memory.keep(name, week.number, found)
        return name, found or before

    with ThreadPoolExecutor(max_workers=10) as pool:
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


def _allocate(week: Week, judgements: dict[str, Any], model: Model, lessons: str, harsh_left: int,
              computed: dict[str, Any], visits: dict[str, Any]) -> dict[str, Any]:
    if not judgements:
        return {}
    return agents.allocate(model, week.desk, judgements, week.pages.get("market"), lessons,
                           week.pages.get("handbook"), max(harsh_left, 0), computed, week.pages.get("closed-files"),
                           {n: _request(week.files.get(n), visits.get(n)) for n in sorted(judgements)}) or {}


def _request(file: Any, visit: Any) -> dict[str, Any]:
    told = {k: file[k] for k in ("asks_for", "notes", "valued_last_year") if k in file} if isinstance(file, dict) else {}
    return (told or {"file": str(file)[:300]}) | ({"visit": visit} if visit else {})


def _opening(memory: Memory, shapes: Shapes) -> dict[str, int]:
    """Each limit as the quarter opened, from the first desk page that was saved."""
    for r in memory.journal():
        if r["tool"] == "credit_read_desk" and r["ok"] and (desk := shapes.figures(r["body"])):
            return {n: b.limit for n, b in desk.borrowers.items()}
    return {}


def _with_proof(week: Week, desk: gate.Desk | None, judgements: dict[str, Any], actor: Actor, computed: dict[str, Any]) -> dict[str, Any]:
    """Adds the limit each borrower needs, summed here and not by a model. What a borrower says of itself proves nothing:
    proof rests on its account or on what the officer saw."""
    found = {}
    for name, judged in judgements.items():
        judged, old = dict(judged), desk.borrowers.get(name) if desk else None
        if name not in actor.visits(week.number):
            judged.pop("papers", None)  # nobody has seen any
        record = str(judged.get("proof_record") or "")
        if judged.get("proof", "none") != "none" and not (agents.cites_read([record], _read(week, name, actor)) and (
                {"statement", "visit", "computed"} & set(record.lower().replace(":", " ").replace(",", " ").split()))):
            judged["proof"] = "none"
        if judged.get("proof") == "cover" and WEAK in computed.get(name, {}) and not re.search(r"\bvisit\b", record.lower()):
            judged["proof"] = "none"  # only its weak payer speaks for it
        if judged.get("proof", "none") == "none" and judged.get("cause") == "timing" and (late := computed.get(name, {}).get(LATE)):
            judged |= {"proof": "cover", "proof_record": f"computed: {late[0]}"}  # the challenger still checks the raise
        if old and type(judged.get("has_to_draw")) is int:
            waiting = rows(week.desk).get(name, {}).get("suppliers_waiting")
            needed = old.drawn + (waiting if type(waiting) is int else 0) + judged["has_to_draw"] * (100 + CUSHION_PCT) // 100
            file = week.files.get(name)
            asks = file.get("asks_for") if isinstance(file, dict) else None
            if type(asks) is int:
                judged["asks_for"] = asks
            if judged.get("proof") == "cover":  # the shortfall runs on for some weeks before the money comes
                needed = max(needed, computed.get(name, {}).get("likely_drawn_in_4_weeks_at_this_pace", 0))
            # nobody is lent more than they asked for, and nobody's room is judged by a request
            judged["needed_limit"] = min(needed, max(asks, old.limit)) if type(asks) is int and asks > 0 else needed
        found[name] = judged
    return found


def _with_need(desk: gate.Desk, week: Week, opening: dict[str, int]) -> gate.Desk:
    waiting = {n: r.get("suppliers_waiting") for n, r in rows(week.desk).items()}
    return replace(desk, borrowers={
        n: replace(b, opening=opening.get(n, 0), need=recent_need(week.statements.get(n), week.number, b.drawn, waiting.get(n) if type(waiting.get(n)) is int else 0))
        for n, b in desk.borrowers.items()})


def _undecided(week: Week, desk: gate.Desk | None, judgements: dict[str, Any], signs: dict[str, diagnosis.Signs]) -> set[str]:
    """Those who ask for more than they have without proof so far, and are not expected to stop, and those whose payer broke off with no
    other account to show whether it still pays: a visit can decide it."""
    unseen = {n for n in judgements if n in signs and any(x.kind == diagnosis.UNSEEN for x in signs[n].slowed.values())}
    asks = {n: f.get("asks_for") for n, f in week.files.items() if isinstance(f, dict)}
    return unseen | {n for n, j in judgements.items() if desk and n in desk.borrowers and type(asks.get(n)) is int and asks[n] > desk.borrowers[n].limit
            and j.get("proof") != "proven" and j.get("chance_of_stopping", 100) < gate.Policy.failing_chance}


def _to_visit(number: int, judgements: dict[str, Any], actor: Actor, undecided: set[str] = frozenset(), waiting: set[str] = frozenset()) -> list[str]:
    """Never seen first, then those not seen for a month. Within each, those whose payer broke off come first, as its papers show whether it will pay, then requests that a visit can decide, then
    the chance of stopping. A borrower whose last two visits showed the same thing is not seen again."""
    seen = actor.reports(number - 1)
    ranked = sorted(judgements, key=lambda n: (n not in waiting, n not in undecided, -judgements[n].get("chance_of_stopping", 0), n))
    never = [n for n in ranked if n not in seen]
    again = [n for n in ranked if n in seen and number - seen[n][-1][0] >= 4
             and not (len(seen[n]) > 1 and seen[n][-1][1] == seen[n][-2][1])]
    return never + again


def _harsh_steps(memory: Memory, number: int) -> int:
    """Harsh steps taken in the last four weeks, this one included."""
    return len({(r["week"], r["args"]["tool"], r["args"]["borrower"]) for r in memory.journal()
                if r["tool"] == "harsh" and r["week"] > number - 4})


def _visit(number: int, known: set[str], wanted: list[str], actor: Actor, memory: Memory, policy: gate.Policy) -> dict[str, Any]:
    made = actor.made(number, VISIT)  # visits already sent this week, so that a restart cannot add more
    allowed, refused = gate.check_visits(known, [n for n in wanted if n not in made],
                                         replace(policy, visits_per_week=policy.visits_per_week - len(made)))
    for name, why in refused:
        if why != "no_visit_left":  # the list is a ranking, so most of it is not visited
            actor.refusal(number, VISIT, name, why)
    for name in allowed:
        actor.write(number, VISIT, {"borrower": name}, name)
    return actor.made(number, VISIT)


def _write(number: int, tool: str, move: gate.Limit | gate.Security, actor: Actor) -> str:
    args = {"borrower": move.borrower, "reason": move.reason}
    if isinstance(move, gate.Limit):
        args["limit"] = move.limit
    outcome = actor.write(number, tool, args, move.borrower)
    actor.decision(number, tool, asdict(move), outcome)
    return outcome


def _took_harsh_step(memory: Memory, number: int, tool: str, borrower: str, outcome: str) -> None:
    if outcome in ("done", "unsure"):  # an unsure one may have happened, so it counts
        memory.note(number, "harsh", {"tool": tool, "borrower": borrower}, outcome)


def _read(week: Week, borrower: str, actor: Actor) -> set[str]:
    """The kinds of record that were read about a borrower this week."""
    read = {"desk"} | {page.replace("-", "") for page in week.pages}
    read.add("computed")
    read |= {kind for kind, records in (("file", week.files), ("statement", week.statements), ("visit", actor.visits(week.number))) if borrower in records}
    return read


def _secure(week: Week, known: set[str], desk: gate.Desk | None, plan: dict[str, Any], actor: Actor,
            memory: Memory, harsh_left: int, judgements: dict[str, Any], planner: Planner | None = None, ahead: Plan | None = None) -> None:
    number = week.number
    moves = [gate.Security(i["borrower"], i["reason"], tuple(map(str, i["evidence"]))) for i in plan.get("security", [])]
    secured = {n for n, b in desk.borrowers.items() if b.secured} if desk else set()
    cited = [m for m in moves if agents.cites_read(list(m.evidence), _read(week, m.borrower, actor))]
    allowed, refused = gate.check_security(known, cited, secured, harsh_left, {n for n, j in judgements.items() if j.get("lost")},
                                            depended_on(week.statements, _names(week), known))
    refused += [(m, "evidence_names_no_record_we_read") for m in moves if not agents.cites_read(list(m.evidence), _read(week, m.borrower, actor))]
    for move in list(allowed):
        gain = planner.secured(ahead, move.borrower) if planner and move.borrower in planner.live else None
        if gain is not None and gain < planner.clear(move.borrower):
            allowed.remove(move)
            refused.append((move, "no_better_than_doing_nothing"))
    for move, why in refused:
        actor.refusal(number, SECURITY, asdict(move), why)
    for move in allowed:
        _took_harsh_step(memory, number, SECURITY, move.borrower, _write(number, SECURITY, move, actor))


def _set_limits(week: Week, desk: gate.Desk, said: dict[str, Any], judgements: dict[str, Any], actor: Actor,
                memory: Memory, model: Model, policy: gate.Policy, harsh_left: int, computed: dict[str, Any],
                planner: Planner | None = None, plan: Plan | None = None) -> None:
    """The plan for the book is the proposal. The allocator may change a part of it where the forecast cannot tell the two
    apart, the challenger sees every risky change, and the gate checks the sums."""
    number = week.number

    def sized(name: str, new: int, reason: str, evidence: tuple[str, ...], plan: Plan | None) -> tuple[str, int, str, tuple[str, ...], str, bool]:
        """(borrower, limit, reason, evidence, proof, whether the challenger has to see it)"""
        old, judged = desk.borrowers[name], judgements.get(name, {})
        proof = judged.get("proof", "none")
        if planner is not None and name in planner.accounts and planner.accounts[name].signs.advance and planner.accounts[name].signs.lots:
            proof = "proven"  # the buyer's advance is in its account
        step = planner is not None and name in planner.accounts and planner.accounts[name].venture > 0
        if step and proof == "none":
            proof = "trial"
        # The forecast carries it to the valuation with this room: a sound business that is short for a time, such as a supplier whose customer stopped.
        lots = planner is not None and name in planner.accounts and planner.accounts[name].signs.lots and not planner.accounts[name].signs.advance
        carried = bool(plan and planner and not step and not lots and new <= plan.limits.get(name, 0) and plan.stops.get(name, 100) < WEAK_CHANCE)
        if carried and proof == "none":
            proof = "cover"
        if new > old.limit:
            least = gate.Limit(name, new, reason, (), chance=judged.get("chance_of_stopping"), proof=proof,
                               needed=max(judged.get("needed_limit") or 0, new), planned=bool(plan and new <= plan.limits.get(name, 0)))
            most = max(gate.most(old, least, policy), old.limit)
            if new > most:
                memory.note(number, f"corrected:{LIMIT}", {"borrower": name}, f"{new} to {most}: all that the proof ({proof}) supports")
                new = most
        risky = not carried and (new * 100 > old.limit * (100 + RISKY_INCREASE_PCT) or new > old.limit and (
            judged.get("chance_of_stopping", 100) >= WEAK_CHANCE or "warning" in judged))
        # A first step is small and is there to find out, so nothing can prove it yet.
        return name, new, reason, evidence, proof, risky and proof != "trial" or gate.harsh(new, old)

    def challenged(one: tuple[str, int, str, tuple[str, ...], str, bool]) -> dict[str, Any] | None:
        name, new, *_, risky = one
        return agents.challenge(model, name, desk.borrowers[name].limit, new, judgements.get(name), week.statements.get(name), week.pages.get("closed-files"),
                                week.files.get(name), computed.get(name), actor.visits(number).get(name)) if risky else None

    def hear(asked: list) -> list:
        with ThreadPoolExecutor(max_workers=5) as pool:
            return list(pool.map(challenged, asked))

    asked = [sized(*one, plan) for one in _proposals(week, desk, said, judgements, actor, memory, planner, plan)]
    answers = hear(asked)
    planned = dict(plan.limits) if plan else {}
    turned_down = {one[0] for one, answer in zip(asked, answers) if one[5] and one[1] > desk.borrowers[one[0]].limit and not (answer and answer["agree"])}
    if planner and plan and turned_down:
        # The funds of a raise that was turned down go to the next best use, and do not lie idle for a week.
        planner.refused |= turned_down
        second = planner.best()
        memory.note(number, "plan_again", {"without": sorted(turned_down)}, {"limits": second.limits, "worth": round(second.value)})
        done = {one[0]: one[1] for one in asked}
        more = [n for n in second.order if n not in turned_down and second.limits[n] > max(done.get(n, 0), desk.borrowers[n].limit)]
        extra = [sized(n, second.limits[n], "Raised with the funds of a raise that the challenger turned down.", ("computed: the plan and the signs in its statement",), second) for n in more]
        extra = [one for one in extra if one[1] > done.get(one[0], 0)]
        for one, answer in zip(extra, hear(extra)):
            if one[5] and not (answer and answer["agree"]):
                continue  # what was agreed to before stays
            at = next((i for i, before in enumerate(asked) if before[0] == one[0]), None)
            if at is not None:
                asked[at], answers[at] = one, answer
            else:
                asked.append(one)
                answers.append(answer)
            planned[one[0]] = max(planned.get(one[0], 0), one[1])
    moves = []
    for (name, new, reason, evidence, proof, risky), answer in zip(asked, answers):
        judged, old, agreed = judgements.get(name, {}), desk.borrowers[name], bool(answer and answer["agree"])
        if risky and not agreed:
            actor.refusal(number, LIMIT, {"borrower": name, "limit": new, "reason": reason}, f"challenger: {answer['why'] if answer and 'why' in answer else 'no answer'}")
            continue
        moves.append(gate.Limit(name, new, reason, evidence, agreed, judged.get("chance_of_stopping"), bool(judged.get("failing")), proof,
                                max(judged.get("needed_limit") or 0, new), idle=old.drawn <= new < old.limit,
                                planned=bool(plan and new <= planned.get(name, 0))))
    allowed, refused = gate.check_limits(desk, moves, policy, harsh_left)
    for move, why in refused:
        actor.refusal(number, LIMIT, asdict(move), why)
    # Every borrower gets a limit every week: where no move passed, the one in force is set again.
    moved = {move.borrower for move in allowed}
    for name, old in desk.borrowers.items():
        if name not in moved and not old.stopped:
            verdict = judgements.get(name, {}).get("verdict") or "no judgement this week"
            allowed.append(gate.Limit(name, old.limit, f"Held: {verdict}", tuple(map(str, judgements.get(name, {}).get("evidence") or ["desk figures"]))))
    free = week.desk.get("unallocated") if isinstance(week.desk, dict) else None
    for move in gate.trim_groups(desk, allowed):
        old = desk.borrowers[move.borrower]
        more = gate.exposure(move.limit, old.drawn) - gate.exposure(old.limit, old.drawn)
        if move.limit > old.limit and type(free) is int and more > free:  # what the desk says is free, not our sum, decides: a smaller raise is better than none
            fits = max(move.limit - (more - max(free, 0)), old.limit)
            memory.note(number, f"corrected:{LIMIT}", {"borrower": move.borrower}, f"{move.limit} to {fits}: the desk has {free} free")
            move = replace(move, limit=fits)
        outcome = _write(number, LIMIT, move, actor)
        answer = actor.made(number, LIMIT).get(move.borrower)
        if isinstance(answer, dict) and type(answer.get("unallocated")) is int:
            free = answer["unallocated"]
        elif type(free) is int and outcome == "done":  # the desk did not say: our own sum
            free -= gate.exposure(move.limit, old.drawn) - gate.exposure(old.limit, old.drawn)
        if gate.harsh(move.limit, old):
            _took_harsh_step(memory, number, LIMIT, move.borrower, outcome)
        if planner and move.limit > old.limit and planner.accounts[move.borrower].venture > 0 and outcome in ("done", "unsure"):
            memory.note(number, "step", {"borrower": move.borrower, "limit": move.limit}, outcome)


def _proposals(week: Week, desk: gate.Desk, said: dict[str, Any], judgements: dict[str, Any], actor: Actor, memory: Memory,
               planner: Planner | None, plan: Plan | None) -> list[tuple[str, int, str, tuple[str, ...]]]:
    """One limit for each borrower, those served first at the head: the plan's, or the allocator's where it is no worse."""
    number, chosen = week.number, {}
    for item in said.get("limits", []):
        if item["borrower"] not in desk.borrowers:
            actor.refusal(number, LIMIT, item, "unknown_borrower")
        elif desk.borrowers[item["borrower"]].stopped:
            actor.refusal(number, LIMIT, item, "stopped_trading")
        elif not agents.cites_read(item["evidence"], _read(week, item["borrower"], actor)):
            actor.refusal(number, LIMIT, item, "evidence_names_no_record_we_read")
        else:
            chosen[item["borrower"]] = item
    found = []
    for name in plan.order if plan else [n for n in chosen]:
        old, item = desk.borrowers[name], chosen.get(name)
        if not plan:  # without statements there is no forecast, and nothing to raise or cut on
            actor.refusal(number, LIMIT, item, "no_forecast_this_week")
            continue
        new = plan.limits[name]
        signs = planner.accounts[name].signs.told()
        reason = (f"{'Raised' if new > old.limit else 'Room taken back' if new < old.limit else 'Held'} by the plan for the whole book: it stops in {plan.stops_still[name]} "
                  f"of 100 outcomes if nothing changes, in {plan.stops[name]} as planned." + (f" {signs[0]}." if signs else ""))
        evidence = tuple(["computed: the plan and the signs in its statement", *map(str, (judgements.get(name, {}).get("evidence") or [])[:3])])
        if item and item["limit"] != new:
            # Two limits that the forecast cannot tell apart: then the allocator, who reads what no sum shows, decides. But room
            # taken may never come back while the desk is over its funds, so it takes no more than the plan does.
            other, room = item["limit"], desk.funds - sum(gate.exposure(plan.limits.get(n, 0), b.drawn) for n, b in desk.borrowers.items())
            fits = other - new <= max(room, 0)
            loss = -planner.differs(plan, name, other) if fits and other >= old.drawn else None
            feeds = other > max(new, old.limit) and plan.stops[name] >= LIKELY_LOST  # new money for one that is likely to stop
            account = planner.accounts[name]
            part = account.committed and bool(account.signs.lots) and old.drawn < other < new  # part of a lot buys nothing
            if loss is not None and not feeds and not part and loss < planner.clear(name) and other >= min(new, old.limit) and not new < old.limit < other:
                new, reason, evidence = other, item["reason"], tuple(map(str, item["evidence"]))
            else:
                memory.note(number, f"corrected:{LIMIT}", {"borrower": name, "limit": other, "reason": item["reason"]},
                            f"{other} to {new}: " + ("it does not fit within the funds" if not fits else "under what is drawn" if other < old.drawn else "no new money for one that is likely to stop" if feeds else "it does not hold the whole lot" if part else "a cut that the plan does not make" if other < min(new, old.limit) else f"the plan is worth {loss} more"))
        elif item:
            reason, evidence = item["reason"], tuple(map(str, item["evidence"]))
        found.append((name, new, reason, evidence))
    return found


def _outlook(number: int, desk: gate.Desk | None, judgements: dict[str, Any], actor: Actor, shapes: Shapes, plan: Plan | None = None,
             gone: set[str] = frozenset()) -> None:
    """Half the analyst's chance, half the forecast's: each misses what the other sees."""
    chances = {name: j["chance_of_stopping"] for name, j in judgements.items()}
    if plan:
        chances = {name: round((chances.get(name, p) + p) / 2) for name, p in plan.stops.items()} | {n: c for n, c in chances.items() if n not in plan.stops}
    if desk:
        chances |= {name: 1 if name in gone else 100 for name, b in desk.borrowers.items() if b.stopped}  # already known: one that repaid and left did not stop
        chances, refused = gate.check_outlook(desk, chances)
        for name, why in refused:
            actor.refusal(number, OUTLOOK, name, why)
    args = shapes.outlook_args(chances) if chances else None
    if args is None:
        actor.refusal(number, OUTLOOK, chances, "not_filed: no chances, or the outlook's shape is not known yet")
    else:
        actor.write(number, OUTLOOK, args)
