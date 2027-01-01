"""Read the desk and save each answer exactly as it came, before anything uses it.

Only the tool names are taken from the brief. Argument names come from the schemas the desk offers.
What the answers look like is not known before the first run, so nothing is interpreted here except
the borrower ids.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Protocol

from .mcp import McpError
from .memory import Memory

PAGES = ("handbook", "closed-files", "market")
STATEMENT_WEEKS = 8  # the most the desk gives in one read
BORROWER = re.compile(r"\bB\d{2}\b")


class Desk(Protocol):
    def tools(self) -> list[dict[str, Any]]: ...
    def ask(self, tool: str, arguments: dict[str, Any], timeout: float = 30) -> tuple[Any, bool]: ...


def spans(week: int) -> list[dict[str, int]]:
    """The statement reads of one week: the eight weeks before the quarter, then the quarter so far.
    The desk gives at most eight weeks at once, and weeks from 1 on only on their own."""
    quarter = [{"from_week": n, "to_week": min(n + STATEMENT_WEEKS - 1, week)} for n in range(1, week + 1, STATEMENT_WEEKS)]
    return [{"from_week": 1 - STATEMENT_WEEKS, "to_week": 0}, *quarter]


@dataclass
class Week:
    number: int
    desk: Any = None
    files: dict[str, Any] = field(default_factory=dict)
    statements: dict[str, Any] = field(default_factory=dict)
    pages: dict[str, Any] = field(default_factory=dict)
    history: dict[str, Any] = field(default_factory=dict)  # the year before the statement begins
    missing: list[str] = field(default_factory=list)  # what could not be read; never treated as empty


class Reader:
    def __init__(self, desk: Desk, memory: Memory):
        self.client, self.memory = desk, memory
        self._schemas: dict[str, dict[str, Any]] | None = None

    def schemas(self) -> dict[str, dict[str, Any]]:
        if self._schemas is None:
            tools = self.client.tools()
            self.memory.note(0, "tools/list", {}, tools)
            self._schemas = {t["name"]: t.get("inputSchema") or {} for t in tools}
        return self._schemas

    def argument(self, tool: str, value: str, usual: str) -> dict[str, str]:
        """The tool's one required argument under the desk's own name for it."""
        required = self.schemas().get(tool, {}).get("required") or []
        return {required[0] if len(required) == 1 else usual: value}

    def call(self, week: int, tool: str, args: dict[str, Any] | None = None) -> tuple[Any, bool]:
        """A read, tried twice. Reading again changes nothing on the desk."""
        args = args or {}
        for attempt in (1, 2):
            try:
                body, wrong = self.client.ask(tool, args)
            except McpError as e:
                body, wrong = str(e), True
                if attempt == 1:
                    continue
            self.memory.note(week, tool, args, body, not wrong)
            return body, not wrong
        raise AssertionError("unreachable")

    def open(self) -> bool:
        """Open the desk once in a run."""
        if any(r["tool"] == "credit_open_desk" and r["ok"] for r in self.memory.journal()):
            return True
        return self.call(0, "credit_open_desk")[1]

    def read_week(self, number: int) -> Week:
        week = Week(number)
        body, ok = self.call(number, "credit_read_desk")
        if not ok:
            week.missing.append("desk")
            return week
        week.desk = body
        self.schemas()  # read once, before the reads that go side by side
        wanted = [(tool, into, f"{name} {b}", b, self.argument(tool, b, "borrower")) for b in sorted(set(BORROWER.findall(json.dumps(body))))
                  for tool, into, name in (("credit_read_file", week.files, "file"), ("credit_read_statement", week.statements, "statement"))]
        wanted += [("credit_read_page", week.pages, f"page {p}", p, self.argument("credit_read_page", p, "page")) for p in PAGES]

        def read(one: tuple[str, dict[str, Any], str, str, dict[str, Any]]) -> tuple[Any, bool]:
            tool, args = one[0], one[4]
            if "from_week" not in self.schemas().get(tool, {}).get("required", []):
                return self.call(number, tool, args)
            answers = [self.call(number, tool, args | span) for span in spans(number)]
            return [a for a, fine in answers if fine], all(fine for _, fine in answers)

        with ThreadPoolExecutor(max_workers=5) as pool:
            for (_, into, name, key, _), (answer, ok) in zip(wanted, pool.map(read, wanted)):
                if ok:
                    into[key] = answer
                else:
                    week.missing.append(name)
        self._history(week)
        return week

    def _history(self, week: Week) -> None:
        """The rest of the year before the quarter, as far back as the desk's own schema allows. It cannot change, so it
        is read once in a run. What fails is named and tried again next week."""
        schema = self.schemas().get("credit_read_statement", {})
        oldest = ((schema.get("properties") or {}).get("from_week") or {}).get("minimum")
        if type(oldest) is not int or "from_week" not in schema.get("required", []):
            return
        ends = range(-STATEMENT_WEEKS, oldest - 1, -STATEMENT_WEEKS)
        wanted = [(b, {"borrower": b, "from_week": max(end - STATEMENT_WEEKS + 1, oldest), "to_week": end}) for b in week.statements for end in ends]
        kept = {json.dumps(r["args"], sort_keys=True): r["body"] for r in self.memory.journal() if r["tool"] == "credit_read_statement" and r["ok"]}
        new = [(b, a) for b, a in wanted if json.dumps(a, sort_keys=True) not in kept]
        with ThreadPoolExecutor(max_workers=5) as pool:
            for (borrower, args), (answer, ok) in zip(new, pool.map(lambda w: self.call(week.number, "credit_read_statement", w[1]), new)):
                if ok:
                    kept[json.dumps(args, sort_keys=True)] = answer
        for borrower in week.statements:
            parts = [kept.get(json.dumps(a, sort_keys=True)) for b, a in wanted if b == borrower]
            if all(p is not None for p in parts):
                week.history[borrower] = parts[::-1]
            else:
                week.missing.append(f"history {borrower}")
