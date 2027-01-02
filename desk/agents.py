"""The three agents. None has a tool: each reads a context and returns JSON that code checks."""

from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path
from typing import Any, Callable

from . import wire
from .llm import Model, ModelError, SpendLimit

logger = logging.getLogger("desk.agents")
PROMPTS = Path(__file__).parent / "prompts"
TIERS = {"analyst": "analyst", "allocator": "judge", "challenger": "judge"}  # which model in models.yaml answers


# The stronger model answers first when this many seconds are left, and the other one when there is less time or money, or no good answer.
DEEP, NEEDS, KEPT_BACK = "deep", {"allocator": 75, "challenger": 15}, {"allocator": 25, "challenger": 5}
# The part of a week by which each has to have answered. A limit set after the week has closed counts for the next.
ANSWER_BY = {"analyst": 0.55, "allocator": 0.85, "challenger": 0.95}
SHORTEST = 87.5  # seconds from the tick to midnight in a practice run: used when the messages do not show the length of a week
_week: list[float] = []  # when it began, and how long it is


def week_begins(began: float | None = None, lasts: float | None = None) -> None:
    _week[:] = [time.monotonic() if began is None else began, lasts or SHORTEST]


def _left(agent: str) -> float | None:
    return _week[0] + ANSWER_BY[agent] * _week[1] - time.monotonic() if _week else None


def _in_time(agent: str, call: Callable[[], Any], kept_back: float = 0) -> Any:
    """The answer, or a ModelError when it is not there in time. The call itself may still end later, and its cost is counted then."""
    left = _left(agent)
    if left is None:
        return call()
    left -= kept_back
    if left < 2:
        raise ModelError("no time left this week")
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(call).result(timeout=left)
    except TimeoutError:
        raise ModelError("no answer in time") from None
    finally:
        pool.shutdown(wait=False)


RECORDS = ("statement", "file", "visit", "handbook", "closedfiles", "market", "desk", "computed")


def cites_read(evidence: Any, read: set[str]) -> bool:
    """Every item names a record, and only records that were read. It does not show that the record says so.
    An item that only quotes our own judgement is passed over: something else must then name a record."""
    if isinstance(evidence, list):
        evidence = [i for i in evidence if not re.match(r"\s*(?:(?:the|our|a|last|prior|previous|earlier) )*(?:judge?ment|view)\b", str(i).lower())]
    if not isinstance(evidence, list) or not evidence:
        return False
    for item in evidence:
        text = re.sub(r"closed[ -]files?", "closedfiles", str(item).lower())
        text = re.sub(r"what[ _]the[ _]bank[ _]did", "computed", text)  # a part of the computed facts, under its own name
        named = {r for r in RECORDS if re.search(rf"\b{r}\b", text)}
        if not named or not named <= read:
            return False
    return True


def shorten(value: Any, chars: int) -> str:
    """Keeps a part of a record within its budget. The end is kept, where a statement's latest weeks are."""
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= chars else f"[{len(text) - chars} earlier characters left out] {text[-chars:]}"


def prompt(parts: dict[str, tuple[Any, int]]) -> str:
    return "\n\n".join(f"## {name}\n{shorten(value, chars)}" for name, (value, chars) in parts.items() if value not in (None, "", [], {}))


def ask(model: Model, agent: str, text: str, valid: Callable[[dict[str, Any]], bool]) -> dict[str, Any] | None:
    """One answer, tried twice. None means that there is no judgement, and nothing may be read into it."""
    system = (PROMPTS / f"{agent}.md").read_text()
    for turn in range(2):
        began, left = time.monotonic(), _left(agent)
        deep = turn == 0 and agent in NEEDS and left is not None and left >= NEEDS[agent]
        tier = DEEP if deep else TIERS[agent]
        try:
            reply = _in_time(agent, lambda: model.complete(tier=tier, system=system, prompt=text), KEPT_BACK[agent] if deep else 0)
            answer = reply.text
            wire.log("model", agent=agent, model=reply.model, seconds=round(time.monotonic() - began, 1), system=system,
                     prompt=text, answer=answer)
            found, _ = json.JSONDecoder().raw_decode(answer, answer.index("{"))  # whatever follows the object is not read
            if valid(found):
                return found
            logger.warning("%s: answer has the wrong shape", agent)
        except SpendLimit as e:
            wire.log("model_failed", agent=agent, why=str(e))
            logger.error("%s: %s", agent, e)
            if not deep:  # the other model costs less
                return None
        except (ModelError, ValueError) as e:
            wire.log("model_failed", agent=agent, why=f"{type(e).__name__}: {e}")
            logger.warning("%s: %s", agent, type(e).__name__)
    return None


def brief(judgement: Any) -> Any:
    """A judgement short enough that ten of them fit in one prompt."""
    if not isinstance(judgement, dict):
        return judgement
    kept = {k: judgement[k] for k in ("week", "chance_of_stopping", "cause", "warning", "needed_limit", "proof") if k in judgement}
    kept |= {k: str(judgement[k])[:300] for k in ("verdict", "would_change_if", "proof_record") if judgement.get(k)}
    kept["evidence"] = [str(i)[:160] for i in (judgement.get("evidence") or [])[:3]]
    return kept


def _cites(item: Any) -> bool:
    return isinstance(item, dict) and isinstance(item.get("borrower"), str) and isinstance(item.get("reason"), str) \
        and isinstance(item.get("evidence"), list)


def analyse(model: Model, borrower: str, file: Any, statement: Any, visit: Any, record: Any, handbook: Any, lessons: str,
            page: Any = None, computed: Any = None, closed: Any = None, market: Any = None) -> dict[str, Any] | None:
    text = prompt({"Borrower": (borrower, 10), "Desk page": (page, 600), "File": (file, 5000),
                   "Computed from the statement": (computed, 5000), "Account statement": (statement, 8000),
                   "Officer's visit": (visit, 1500), "What we judged before": (record, 1500),
                   "Handbook": (handbook, 4000), "Closed files of earlier years": (closed, 5000),
                   "Market": (market, 3000), "Lessons": (lessons, 1500)})
    given = {name for name, value in (("file", file), ("statement", statement), ("visit", visit), ("handbook", handbook), ("desk", page),
                                       ("computed", computed), ("closedfiles", closed), ("market", market)) if value}
    return ask(model, "analyst", text, lambda a: type(a.get("chance_of_stopping")) is int and 0 <= a["chance_of_stopping"] <= 100
               and (a.get("has_to_draw") is None or type(a["has_to_draw"]) is int and a["has_to_draw"] >= 0)
               and a.get("proof", "none") in ("proven", "early", "cover", "none")
               and a.get("papers", "none") in ("confirmed", "unconfirmed", "none")
               and cites_read(a.get("evidence"), given))


def allocate(model: Model, desk: Any, judgements: dict[str, Any], market: Any, lessons: str,
             handbook: Any = None, harsh_left: int | None = None, computed: Any = None,
             closed: Any = None, requests: Any = None) -> dict[str, Any] | None:
    text = prompt({"Desk": (desk, 3000), "Harsh steps left": (harsh_left, 10), "Judgements": ({n: brief(j) for n, j in judgements.items()}, 14000),
                   "Requests, file notes and visits": (requests, 9000), "Facts from the statements": ({n: {k: v for k, v in c.items() if k != "year_before_in_and_out"} for n, c in (computed or {}).items()}, 26000),
                   "Market": (market, 3000), "Handbook": (handbook, 3000), "Closed files of earlier years": (closed, 5000),
                   "Lessons": (lessons, 1500)})
    return ask(model, "allocator", text, lambda a: all(isinstance(a.get(k, []), list) for k in ("limits", "security", "visits"))
               and all(_cites(x) and type(x.get("limit")) is int for x in a.get("limits", []))
               and all(_cites(x) for x in a.get("security", []))
               and all(isinstance(x, str) for x in a.get("visits", [])))


def challenge(model: Model, borrower: str, old: int, new: int, judgement: Any, statement: Any, closed: Any,
              file: Any = None, computed: Any = None, visit: Any = None) -> dict[str, Any] | None:
    text = prompt({"Change": (f"{borrower}: limit {old} to {new}", 100), "Judgement": (judgement, 2000),
                   "File": (file, 2000), "Officer's visit": (visit, 1500), "Computed from the statement": (computed, 5000),
                   "Account statement": (statement, 8000), "Closed files of earlier years": (closed, 5000)})
    return ask(model, "challenger", text, lambda a: type(a.get("agree")) is bool)
