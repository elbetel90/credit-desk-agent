"""A desk that answers from a saved journal, so a captured week can be read again without Sim Hours.

It shows what was seen, not how borrowers would have answered a different limit.
"""

from __future__ import annotations

from typing import Any

from .memory import canonical


class Replay:
    def __init__(self, journal: list[dict[str, Any]]):
        self._answers = {(r["tool"], canonical(r["args"])): (r["body"], not r["ok"]) for r in journal}

    def tools(self) -> list[dict[str, Any]]:
        return self._answers.get(("tools/list", "{}"), ([], False))[0]

    def ask(self, tool: str, arguments: dict[str, Any], timeout: float = 30) -> tuple[Any, bool]:
        return self._answers.get((tool, canonical(arguments)), ("not_in_journal", True))
