"""The three agents. None has a tool: each reads a context and returns JSON that code checks."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable

from .llm import Model, ModelError, SpendLimit

logger = logging.getLogger("desk.agents")
PROMPTS = Path(__file__).parent / "prompts"
TIER = "judge"


def shorten(value: Any, chars: int) -> str:
    """Keeps a part of a record within its budget. The end is kept, where a statement's latest weeks are."""
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= chars else f"[{len(text) - chars} earlier characters left out] {text[-chars:]}"


def prompt(parts: dict[str, tuple[Any, int]]) -> str:
    return "\n\n".join(f"## {name}\n{shorten(value, chars)}" for name, (value, chars) in parts.items() if value not in (None, "", [], {}))


def ask(model: Model, agent: str, text: str, valid: Callable[[dict[str, Any]], bool]) -> dict[str, Any] | None:
    """One answer, tried twice. None means that there is no judgement, and nothing may be read into it."""
    system = (PROMPTS / f"{agent}.md").read_text()
    for _ in range(2):
        try:
            answer = model.complete(tier=TIER, system=system, prompt=text).text
            found = json.loads(answer[answer.index("{"):answer.rindex("}") + 1])
            if valid(found):
                return found
            logger.warning("%s: answer has the wrong shape", agent)
        except SpendLimit as e:
            logger.error("%s: %s", agent, e)
            return None
        except (ModelError, ValueError) as e:
            logger.warning("%s: %s", agent, type(e).__name__)
    return None


def _cites(item: Any) -> bool:
    return isinstance(item, dict) and isinstance(item.get("borrower"), str) and isinstance(item.get("reason"), str) \
        and isinstance(item.get("evidence"), list)


def analyse(model: Model, borrower: str, file: Any, statement: Any, visit: Any, record: Any, handbook: Any, lessons: str) -> dict[str, Any] | None:
    text = prompt({"Borrower": (borrower, 10), "File": (file, 5000), "Account statement": (statement, 8000),
                   "Officer's visit": (visit, 1500), "What we judged before": (record, 1500),
                   "Handbook": (handbook, 4000), "Lessons": (lessons, 1500)})
    return ask(model, "analyst", text, lambda a: type(a.get("chance_of_stopping")) is int and 0 <= a["chance_of_stopping"] <= 100
               and isinstance(a.get("evidence"), list) and bool(a["evidence"]))


def allocate(model: Model, desk: Any, judgements: dict[str, Any], market: Any, lessons: str) -> dict[str, Any] | None:
    text = prompt({"Desk": (desk, 3000), "Judgements": (judgements, 14000), "Market": (market, 3000), "Lessons": (lessons, 1500)})
    return ask(model, "allocator", text, lambda a: all(isinstance(a.get(k, []), list) for k in ("limits", "security", "visits"))
               and all(_cites(x) and type(x.get("limit")) is int for x in a.get("limits", []))
               and all(_cites(x) for x in a.get("security", []))
               and all(isinstance(x, str) for x in a.get("visits", [])))


def challenge(model: Model, borrower: str, old: int, new: int, judgement: Any, statement: Any, closed: Any) -> dict[str, Any] | None:
    text = prompt({"Change": (f"{borrower}: limit {old} to {new}", 100), "Judgement": (judgement, 2000),
                   "Account statement": (statement, 8000), "Closed files of earlier years": (closed, 5000)})
    return ask(model, "challenger", text, lambda a: type(a.get("agree")) is bool)
