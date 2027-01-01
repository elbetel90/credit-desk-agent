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

from . import agents, gate
from .actor import LIMIT, OUTLOOK, SECURITY, VISIT, Actor
from .facts import LATE, RECENT, WEAK, depended_on, facts, links, recent_need, year
from .facts import rows as entries
from .forecast import Forecast, account
from .llm import Model
from .memory import Memory
from .reader import Reader, Week

OUTLOOK_WEEKS = (2, 6, 10)
LAST_WEEK = 13  # a tick after it says the book has been valued
RISKY_INCREASE_PCT, WEAK_CHANCE = 10, 30
CUSHION_PCT = 5  # provisional: added to what it has to draw, so that a whole lot does not miss by a little
MARGIN_PCT = 10  # provisional: left above what a borrower needs when its idle room is lent on
PAID_BACK_PCT = 50  # provisional: the share of its opening limit that one who has paid back keeps at least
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
             policy: gate.Policy = gate.Policy(), lessons: str = "") -> bool:
    """False when the desk could not be read, so that the week is tried again."""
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
    judgements = _judge(week, list(set(week.files | week.statements) - stopped), memory, model, lessons, actor.visits(number), computed)
    known = (set(week.files) | set(week.statements) | set(desk.borrowers if desk else ())) - stopped
    # A visit uses no funds, so it needs only to know the borrower. The riskiest are seen first.
    seen = _visit(number, known, _to_visit(number, judgements, actor, _undecided(week, desk, judgements)), actor, memory, policy)
    if seen:
        judgements |= _judge(week, list(seen), memory, model, lessons, actor.visits(number), computed)
    judgements = _with_proof(week, desk, judgements, actor, computed)
    _confirm(week, judgements, memory, actor, policy, computed)
    ahead = _forecast(week, desk, judgements, computed)
    plan = _allocate(week, judgements, model, lessons, left, computed, actor.visits(number))
    _secure(week, known, desk, plan, actor, memory, left, judgements, ahead)
    if desk:
        left = policy.harsh_steps_per_4_weeks - _harsh_steps(memory, number)
        _set_limits(week, desk, plan, judgements, actor, memory, model, policy, left, computed, ahead)
    if number in OUTLOOK_WEEKS:
        _outlook(number, desk, judgements, actor, shapes)
    return True


def _forecast(week: Week, desk: gate.Desk | None, judgements: dict[str, Any], computed: dict[str, Any]) -> Forecast | None:
    """The book played on to the valuation with nothing changed. Every cut, raise and request for security is measured
    against it. The allocator is shown what it says of each borrower."""
    lines = rows(week.desk)
    if not desk or not week.statements:
        return None
    accounts = {}
    for name, b in desk.borrowers.items():
        file = week.files.get(name)
        worth = file.get("valued_last_year") if isinstance(file, dict) else None
        accounts[name] = account(lines.get(name, {}) | {"limit": b.limit, "drawn": b.drawn}, b.opening, worth if type(worth) is int else 0,
                                 week.statements.get(name), week.history.get(name), week.number, judgements.get(name))
    ahead = Forecast(accounts, _names(week), week.number)
    for name in judgements:
        if name in computed and name in accounts:
            computed[name]["if_we_change_nothing"] = (f"it stops before the valuation in {ahead.stops(name)} of 100 outcomes looked at, "
                                                      f"and draws at most {ahead.uses(name)}")
    return ahead


def _gain(ahead: Forecast | None, memory: Memory, number: int, name: str, limit: int | None = None, secure: bool = False) -> int | None:
    """What one move adds to the book over doing nothing, kept with the week so that it can be set beside what happened."""
    if not ahead or name not in ahead.accounts:
        return None
    gain = ahead.gain(name, limit, secure)
    memory.note(number, "forecast", {"borrower": name, "limit": limit, "security": secure}, {
        "gain_over_doing_nothing": gain, "counts_from": ahead.clear(name), "stops_if_nothing_changes_pct": ahead.stops(name)})
    return gain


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


def _undecided(week: Week, desk: gate.Desk | None, judgements: dict[str, Any]) -> set[str]:
    """Those who ask for more than they have without proof so far, and are not expected to stop: a visit can decide it."""
    asks = {n: f.get("asks_for") for n, f in week.files.items() if isinstance(f, dict)}
    return {n for n, j in judgements.items() if desk and n in desk.borrowers and type(asks.get(n)) is int and asks[n] > desk.borrowers[n].limit
            and j.get("proof") != "proven" and j.get("chance_of_stopping", 100) < gate.Policy.failing_chance}


def _to_visit(number: int, judgements: dict[str, Any], actor: Actor, undecided: set[str] = frozenset()) -> list[str]:
    """Never seen first, then those not seen for a month. Within each, requests that a visit can decide come first, then
    the chance of stopping. A borrower whose last two visits showed the same thing is not seen again."""
    seen = actor.reports(number - 1)
    ranked = sorted(judgements, key=lambda n: (n not in undecided, -judgements[n].get("chance_of_stopping", 0), n))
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
            memory: Memory, harsh_left: int, judgements: dict[str, Any], ahead: Forecast | None = None) -> None:
    number = week.number
    moves = [gate.Security(i["borrower"], i["reason"], tuple(map(str, i["evidence"]))) for i in plan.get("security", [])]
    secured = {n for n, b in desk.borrowers.items() if b.secured} if desk else set()
    cited = [m for m in moves if agents.cites_read(list(m.evidence), _read(week, m.borrower, actor))]
    allowed, refused = gate.check_security(known, cited, secured, harsh_left, {n for n, j in judgements.items() if j.get("lost")},
                                            depended_on(week.statements, _names(week), known))
    refused += [(m, "evidence_names_no_record_we_read") for m in moves if not agents.cites_read(list(m.evidence), _read(week, m.borrower, actor))]
    for move in list(allowed):
        gain = _gain(ahead, memory, number, move.borrower, secure=True)
        if gain is not None and gain < ahead.clear(move.borrower):
            allowed.remove(move)
            refused.append((move, "no_better_than_doing_nothing"))
    for move, why in refused:
        actor.refusal(number, SECURITY, asdict(move), why)
    for move in allowed:
        _took_harsh_step(memory, number, SECURITY, move.borrower, _write(number, SECURITY, move, actor))


def _set_limits(week: Week, desk: gate.Desk, plan: dict[str, Any], judgements: dict[str, Any], actor: Actor,
                memory: Memory, model: Model, policy: gate.Policy, harsh_left: int, computed: dict[str, Any],
                ahead: Forecast | None = None) -> None:
    moves = []
    decided = {item["borrower"] for item in plan.get("limits", [])}
    for name in sorted(set(judgements) - decided) if plan else []:
        actor.refusal(week.number, LIMIT, name, "no_decision")
    extra = _left_out(desk, plan, judgements, policy)
    instead = {i["borrower"] for i in extra}
    asked = []  # each change with its size, and whether the challenger has to see it
    for item in [i for i in plan.get("limits", []) if i["borrower"] not in instead] + extra:
        name, new = item["borrower"], item["limit"]
        old = desk.borrowers.get(name)
        judged = judgements.get(name, {})
        if old and new > old.limit:
            least = gate.Limit(name, new, item["reason"], (), chance=judged.get("chance_of_stopping"), proof=judged.get("proof", "none"), needed=judged.get("needed_limit"))
            new = min(new, max(gate.most(old, least, policy), old.limit))
            if new != item["limit"]:
                memory.note(week.number, f"corrected:{LIMIT}", {"borrower": name}, f"{item['limit']} to {new}: all that the proof ({least.proof}) supports")
        risky = False
        if old:
            risky = new * 100 > old.limit * (100 + RISKY_INCREASE_PCT) or new > old.limit and (
                judged.get("chance_of_stopping", 100) >= WEAK_CHANCE or "warning" in judged)
            risky = risky or gate.harsh(new, old)
        asked.append((item, name, new, risky))

    def challenged(one: tuple[dict[str, Any], str, int, bool]) -> dict[str, Any] | None:
        _, name, new, risky = one
        return agents.challenge(model, name, desk.borrowers[name].limit, new, judgements.get(name), week.statements.get(name), week.pages.get("closed-files"),
                                week.files.get(name), computed.get(name), actor.visits(week.number).get(name)) if risky else None

    with ThreadPoolExecutor(max_workers=5) as pool:
        answers = list(pool.map(challenged, asked))
    for (item, name, new, risky), said in zip(asked, answers):
        judged, agreed = judgements.get(name, {}), bool(said and said["agree"])
        if risky and not agreed:
            actor.refusal(week.number, LIMIT, item, f"challenger: {said['why'] if said and 'why' in said else 'no answer'}")
            continue
        move = gate.Limit(name, new, item["reason"], tuple(map(str, item["evidence"])), agreed,
                          judged.get("chance_of_stopping"), bool(judged.get("failing")), judged.get("proof", "none"), judged.get("needed_limit"))
        if not agents.cites_read(item["evidence"], _read(week, name, actor)):
            actor.refusal(week.number, LIMIT, asdict(move), "evidence_names_no_record_we_read")
            continue
        moves.append(move)
    moves = _better_than_nothing(week.number, desk, _close_room(desk, moves, judgements, policy), judgements, ahead, actor, memory)
    soon = {n: _needs_soon(n, desk, week, computed) for n in desk.borrowers}
    useless = [m for m in moves if m.proof == "cover" and m.limit > desk.borrowers[m.borrower].limit >= _ordinary(m.borrower, desk, computed)
               and (m.needed or 0) > m.limit]
    for move in useless:  # a part of a purchase buys nothing, and the account is not short: the money does more elsewhere
        actor.refusal(week.number, LIMIT, asdict(move), "too_small_for_what_it_has_to_buy")
    moves = sorted((m for m in moves if m not in useless), key=lambda m: _urgency(m, desk, soon))
    keep = _keeps(desk, judgements, computed, soon, set(week.history), ahead)
    moves = gate.fund(desk, moves, keep, policy)
    allowed, refused = gate.check_limits(desk, moves, policy, harsh_left)
    for move, why in refused:
        actor.refusal(week.number, LIMIT, asdict(move), why)
    # Every borrower gets a limit every week: where no move passed, the one in force is set again.
    moved = {move.borrower for move in allowed}
    for name, old in desk.borrowers.items():
        if name not in moved and not old.stopped:
            verdict = judgements.get(name, {}).get("verdict") or "no judgement this week"
            allowed.append(gate.Limit(name, old.limit, f"Held: {verdict}", tuple(map(str, judgements.get(name, {}).get("evidence") or ["desk figures"]))))
    for move in gate.trim_groups(desk, allowed):
        outcome = _write(week.number, LIMIT, move, actor)
        if gate.harsh(move.limit, desk.borrowers[move.borrower]):
            _took_harsh_step(memory, week.number, LIMIT, move.borrower, outcome)


def _better_than_nothing(number: int, desk: gate.Desk, moves: list[gate.Limit], judgements: dict[str, Any], ahead: Forecast | None,
                         actor: Actor, memory: Memory) -> list[gate.Limit]:
    """That a borrower is in trouble does not say that a cut helps. A cut has to leave the whole book clearly better off than
    doing nothing. A raise rests on its own proof: it is refused only where it would leave the book clearly worse off and the
    analyst, too, does not see a matter of timing. Early in a quarter the forecast alone raises false alarms."""
    kept = []
    for move in moves:
        old = desk.borrowers.get(move.borrower)
        gain = _gain(ahead, memory, number, move.borrower, move.limit) if old and not old.stopped and move.limit != old.limit else None
        judged = judgements.get(move.borrower, {})
        if gain is None:
            kept.append(move)
        elif move.limit < old.limit and ahead.accounts[move.borrower].slowed and not judged.get("broke_outside"):
            actor.refusal(number, LIMIT, asdict(move), "waits_for_a_payer_and_no_record_shows_that_it_is_gone")
        elif move.limit < old.limit and gain < ahead.clear(move.borrower):
            actor.refusal(number, LIMIT, asdict(move), "no_better_than_doing_nothing")
        elif move.limit > old.limit and gain < -ahead.clear(move.borrower) and judged.get("cause") in ("lasting", "unclear"):
            actor.refusal(number, LIMIT, asdict(move), "worse_than_doing_nothing")
        else:
            kept.append(move)
    return kept


def _ordinary(name: str, desk: gate.Desk, computed: dict[str, Any]) -> int:
    """What its everyday trade needs, without any large purchase: lately, or in four weeks at the present pace."""
    return max(desk.borrowers[name].need, computed.get(name, {}).get("likely_drawn_in_4_weeks_at_this_pace", 0))


def _needs_soon(name: str, desk: gate.Desk, week: Week, computed: dict[str, Any]) -> int:
    """The most it is likely to draw in the next four weeks: at its present pace, or as in the same weeks a year ago."""
    found, b = computed.get(name, {}), desk.borrowers[name]
    waiting = rows(week.desk).get(name, {}).get("suppliers_waiting")
    season = found.get("same_coming_weeks_a_year_ago", {}).get("extra_drawn_in_the_next_4_weeks", 0)
    return max(_ordinary(name, desk, computed), b.drawn + (waiting if type(waiting) is int else 0) + season)


def _urgency(move: gate.Limit, desk: gate.Desk, soon: dict[str, int]) -> int:
    """Which raise gets scarce funds first: a sound business about to run out, a proven purchase, then the rest. Among
    equals the allocator's order stands."""
    short = soon[move.borrower] > desk.borrowers[move.borrower].limit if move.borrower in soon else False
    return 0 if move.proof == "cover" and short else 1 if move.proof == "proven" else 2


def _keeps(desk: gate.Desk, judgements: dict[str, Any], computed: dict[str, Any], soon: dict[str, int], known: set[str],
           ahead: Forecast | None = None) -> dict[str, int]:
    """The room each borrower must be left with when another's raise needs funds. Room is idle only when a year of the account
    shows what is coming, and when no outcome up to the valuation uses it: room taken while the desk is over its funds cannot
    be given back. One that is short of money uses all it has, also when it is likely to fail: its room is not idle."""
    keep = {}
    for name, j in judgements.items():
        b = desk.borrowers.get(name)
        if not b or b.stopped or name not in known or "needed_limit" not in j:
            continue
        ordinary = _ordinary(name, desk, computed)
        whole = max(j["needed_limit"], soon[name], computed.get(name, {}).get("likely_most_drawn_if_last_year_repeats", 0))
        if whole > b.limit >= ordinary:
            whole = ordinary  # what it waits to buy does not fit anyway, so the room does nothing for it
        found = computed.get(name, {})
        if ahead and name in ahead.accounts and ahead.uses(name) * 2 < b.need:
            # It has paid back: the most it drew in the last weeks no longer says what it will need. A cushion stays.
            whole = max(j["needed_limit"], found.get("likely_drawn_in_4_weeks_at_this_pace", 0), found.get("likely_most_drawn_if_last_year_repeats", 0),
                        b.opening * PAID_BACK_PCT // 100)
        else:
            whole = max(whole, b.need)
        keep[name] = max(whole, ahead.uses(name) if ahead and name in ahead.accounts else 0) * (100 + MARGIN_PCT) // 100
    return keep


def _left_out(desk: gate.Desk, plan: dict[str, Any], judgements: dict[str, Any], policy: gate.Policy) -> list[dict[str, Any]]:
    """Raises that a record supports and the allocator did not propose, the safest first and after its own. They pass the
    same checks as any other, the challenger's included."""
    if not plan:
        return []
    raised = {i["borrower"] for i in plan.get("limits", []) if (b := desk.borrowers.get(i["borrower"])) and i["limit"] > b.limit}
    found = []
    for name, judged in sorted(judgements.items(), key=lambda j: (j[1].get("proof") != "cover", j[1].get("chance_of_stopping", 100))):
        old, proof = desk.borrowers.get(name), judged.get("proof")
        # A sound business short of room may well stop: that is the reason to cover it, not a reason against.
        likely = judged.get("cause") == "lasting" if proof == "cover" else judged.get("chance_of_stopping", 100) >= policy.failing_chance
        if not old or old.stopped or name in raised or likely:
            continue
        want = judged.get("needed_limit", 0) if proof in ("proven", "cover") else judged.get("asks_for", 0) if proof == "early" else 0
        if want > old.limit:
            found.append({"borrower": name, "limit": want, "reason": f"Raise: the proof is {proof}", "evidence": [judged["proof_record"]]})
    return found


def _close_room(desk: gate.Desk, moves: list[gate.Limit], judgements: dict[str, Any], policy: gate.Policy) -> list[gate.Limit]:
    """A borrower likely to stop for a lasting cause keeps no unused room, whatever the allocator left out."""
    for name, old in desk.borrowers.items():
        judged = judgements.get(name, {})
        if old.stopped or judged.get("proof") == "proven" or not judged.get("failing"):
            continue
        floor = max(old.drawn, old.need)
        if 0 < floor < old.limit and not any(m.borrower == name and m.limit <= floor for m in moves):
            moves = [m for m in moves if m.borrower != name]
            moves.append(gate.Limit(name, floor, "Likely to stop for a lasting cause: no room beyond what it has needed lately",
                                    tuple(map(str, judged["evidence"])), chance=judged["chance_of_stopping"], lasting=True))
    return moves


def _outlook(number: int, desk: gate.Desk | None, judgements: dict[str, Any], actor: Actor, shapes: Shapes) -> None:
    chances = {name: j["chance_of_stopping"] for name, j in judgements.items()}
    if desk:
        chances |= {name: 100 for name, b in desk.borrowers.items() if b.stopped}  # already known
        chances, refused = gate.check_outlook(desk, chances)
        for name, why in refused:
            actor.refusal(number, OUTLOOK, name, why)
    args = shapes.outlook_args(chances) if chances else None
    if args is None:
        actor.refusal(number, OUTLOOK, chances, "not_filed: no chances, or the outlook's shape is not known yet")
    else:
        actor.write(number, OUTLOOK, args)
