"""python -m evals.quarter [first seed] [books] [mood ...]: whole quarters on an invented desk that answers to our limits,
each beside the same quarter with nothing changed.

One week's right answer does not show what it leads to. Here a borrower that is cut runs out sooner, its supplier loses
a customer, and the book is valued 13 weeks after the last decision. The desk follows the published rules with its
own figures, drawn anew for each book: none comes from desk/forecast.py. From the practice runs it takes only how long a borrower lasts
that waits for a payer, and that a supplier outlives the loss of one customer, so that doing nothing is as good here as it was there. With a mood, a stand-in
answers for the agents and nothing is spent. "gloomy" calls every borrower that is short of money a lost one: the code has
to keep that from doing harm. "fair" reads the cause rightly three times in four. "real" uses the real agents and the test budget.
"""

from __future__ import annotations

import json
import logging
import random
import re
import shutil
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from desk.actor import Actor
from desk.llm import Answer, connect
from desk.memory import Memory
from desk.reader import Reader
from desk.week import Shapes, run_week

from .book import CLOSED, NAMES

LAST, VALUED, OLDEST = 13, 26, -59
FAST = "/dev/shm" if Path("/dev/shm").is_dir() else None  # a test's journal need not survive the computer
HANDBOOK = """HANDBOOK
Limits are set for 13 weeks. The book is then left for another 13 weeks and valued: interest received, less what is lost on
borrowers that stop trading, plus the worth of each one that still trades with us. One that skipped a purchase it could
have sold at a profit is worth a third. Funds: an open limit uses its amount, or what is drawn where that is higher.
What a stopped borrower owes stays used for twelve weeks. While the desk is over its funds no limit can be raised.
A borrower short of money first keeps suppliers waiting, up to an eighth of its opening limit, then goes over its limit. After five weeks
over it stops trading. Other bills are paid even when that takes it over. Goods sold as one lot are skipped when the lot does not fit.
Registering security, or a limit under what is drawn, is a harsh step. Interest is 0.35% a week."""


@dataclass
class Firm:
    kind: str
    limit: int
    drawn: float
    worth: int
    sells: dict[str, float]
    costs: float
    note: str = "Never late. No request."
    seen: str = "Open and working."
    asks: int = 0
    payer: str = ""  # one that pays little since week -3
    usual: float = 0
    pays_again: int = 0  # the week it does; 0: never
    drift: float = 0.0  # receipts lost each week of the quarter
    season: tuple[int, int, float] = (0, 0, 0.0)  # first week, weeks, and stock bought in each; sold six weeks later
    lot: int = 0
    lot_week: int = 0
    paid_for: bool = False  # the buyer of the lot has paid a deposit
    broken: bool = False  # what it lost does not come back
    id: str = ""
    name: str = ""
    opening: int = 0
    waiting: float = 0
    over: int = 0
    stopped: int = 0
    skipped: bool = False
    bought: int = 0
    shunned: int = 0  # the last week in which the register costs it trade
    rows: dict[int, list[tuple[str, str, int]]] = field(default_factory=lambda: defaultdict(list))


class Quarter:
    """Answers as the real desk does, and lets a week pass."""

    def __init__(self, seed: int):
        self.draw, self.week, self.earned, self.visits = random.Random(seed), 1, 0.0, 0
        self.firms = self._firms()
        self.draw.shuffle(self.firms)
        for n, (f, name) in enumerate(zip(self.firms, self.draw.sample(NAMES, len(self.firms))), 1):
            f.id, f.name, f.opening = f"B{n:02}", f"{name} {f.kind.title()}", f.limit
        names = {f.kind: f.name for f in self.firms}
        for f in self.firms:
            f.sells = {names.get(p, p): n for p, n in f.sells.items()}
        self.by_id, self.by_name = {f.id: f for f in self.firms}, {f.name: f for f in self.firms}
        for week in range(OLDEST, 1):
            self._trade(week, past=True)
        self.funds = round(sum(max(f.limit, f.drawn) for f in self.firms) * self.draw.uniform(0.97, 1.02))

    def _firms(self) -> list[Firm]:
        d = self.draw
        size = lambda low, high: int(round(d.uniform(low, high), -1))
        firms = []
        for n, chance in (("roads", 0.75), ("pipes", 0.35)):  # two that wait for a payer; not told apart by their kind
            usual, again = size(500, 900), d.random() < chance
            limit = size(6, 9) * 10 + int(usual * 7.5)
            firms.append(Firm(n, limit, limit * d.uniform(0.66, 0.76), size(3000, 5000), {"Shop sales": usual * 0.9}, usual * 1.78,
                              f"Its main payer, {n} authority, is behind. Asks for more until it pays.", "Crews on site. The work is signed off and unpaid." if again else "Crews sent home. The payer's office is shut.",
                              round(limit * 1.4), f"{n.title()} authority", usual, d.randint(4, 11) if again else 0, broken=not again))
        customers = {"roads": size(300, 500), "pipes": size(300, 500), "fitter": size(300, 450)}
        total = sum(customers.values()) + size(900, 1300)
        limit = int(total * 3.2)
        firms.append(Firm("merchant", limit, limit * d.uniform(0.74, 0.84), size(4000, 6000), customers | {"Counter sales": total - sum(customers.values())}, total * d.uniform(0.94, 1.0)))
        usual = size(350, 600)
        firms.append(Firm("fitter", usual * 11, usual * 11 * d.uniform(0.8, 0.88), size(2500, 4000), {"Small jobs": usual * 1.2}, usual * 2.2, "Its main customer is building less. Asks for more.",
                          "Half the yard is empty.", usual * 14, "Tower builders", usual, 0, broken=True))
        stock = size(900, 1300)
        start = d.randint(5, 8)
        firms.append(Firm("season", int(stock * 4.4), stock * d.uniform(0.8, 1.2), size(3000, 5000), {"Retailers": 1000}, 1000, "No request.", season=(start, 3, stock)))
        for kind, paid in (("exporter", True), ("trader", False)):
            lot = size(5000, 8000)
            firms.append(Firm(kind, int(lot * 0.45), lot * 0.3, size(4000, 7000), {"Local sales": 300}, 303, "Asks for more to buy one lot for an export order.",
                              "The buyer's deposit slip is in the file." if paid else "The order is not signed and no deposit was paid.", int(lot * 1.4), lot=lot, lot_week=d.randint(3, 7), paid_for=paid, broken=not paid))
        sales = size(1100, 1600)
        firms.append(Firm("grocer", sales * 5, sales * 5 * d.uniform(0.8, 0.88), size(1500, 3000), {"Households": sales}, sales * 1.03, "A new market has opened nearby.", drift=sales * 0.006, broken=True))
        sales = size(900, 1400)
        firms.append(Firm("baker", int(sales * 3.5), sales * 3.5 * d.uniform(0.82, 0.9), size(2500, 4000), {"Cafes": sales}, sales * d.uniform(1.02, 1.05)))  # sound, but it may run out after the last decision
        firms.append(Firm("weaver", size(4000, 7000), size(1200, 2000), size(2500, 4000), {"Exporters": 800}, 790))
        return firms

    # What a week does

    def _trade(self, week: int, past: bool = False) -> None:
        for f in self.firms:
            if f.stopped:
                continue
            money = 0.0
            for payer, usual in f.sells.items():
                other = self.by_name.get(payer)
                if other and other.stopped:
                    usual = 0 if week - other.stopped < 9 else usual * 0.4
                money += self._row(f, week, "in", payer, usual * self.draw.uniform(0.97, 1.03) - f.drift * max(week, 0) / len(f.sells))
            if f.payer:
                late = week >= -3 and not (f.pays_again and week >= f.pays_again)
                due = f.usual * (0.2 if late else 1) + (f.usual * 0.8 * (week + 3 - (week - f.pays_again)) * 0.45 if f.pays_again and 0 <= week - f.pays_again < 2 else 0)
                money += self._row(f, week, "in", f.payer, due)
            if week <= f.shunned:
                lost = money * 0.28
                f.rows[week] = [(w, p, round(n * 0.72)) if w == "in" else (w, p, n) for w, p, n in f.rows[week]]
                money -= lost
            out = self._row(f, week, "out", "Goods and wages", f.costs * self.draw.uniform(0.98, 1.02))
            at = week if week > 0 else week + 52
            first, weeks, stock = f.season
            if weeks and first <= at < first + weeks:
                out += self._row(f, week, "out", "Season stock", stock)
            if weeks and first + 6 <= at < first + 6 + weeks:
                money += self._row(f, week, "in", "Season buyers", stock * 1.1)
            if past:
                continue
            need = f.drawn + f.waiting + out - money
            if f.lot and week == f.lot_week:
                if need + f.lot <= f.limit:
                    need += self._row(f, week, "out", "One lot", f.lot)
                    f.bought = week
                else:
                    f.skipped = f.paid_for  # one that nobody had paid towards was no loss
            if f.bought and week == f.bought + 5:
                need -= self._row(f, week, "in", "Lot buyer", f.lot * (1.1 if f.paid_for else 0.6))
            need = max(need, 0)
            f.waiting = min(max(need - f.limit, 0), f.opening / 8)
            f.drawn = need - f.waiting
            f.over = f.over + 1 if f.drawn > f.limit else 0
            self.earned += 0.0035 * f.drawn
            if f.over >= 5:
                f.stopped = week

    def _row(self, f: Firm, week: int, way: str, party: str, amount: float) -> float:
        if round(amount) > 0:
            f.rows[week].append((way, party, round(amount)))
        return max(amount, 0)

    def close(self) -> None:
        self._trade(self.week)
        self.week, self.visits = self.week + 1, 0

    def value(self) -> int:
        total = self.earned
        for f in self.firms:
            if f.stopped or f.over:
                back = 0.38 - 0.02 * max((f.stopped or VALUED) - 4, 0) + (0.1 if f.shunned else 0)
                total -= f.drawn * (1 - max(back, 0.12))
            else:
                total += f.worth * (1 / 3 if f.skipped else 1)
        return round(total)

    # What the desk answers

    def unallocated(self) -> int:
        return round(self.funds - sum((f.drawn if self.week - f.stopped < 12 else 0) if f.stopped else max(f.limit, f.drawn) for f in self.firms))

    def tools(self) -> list[dict[str, Any]]:
        needs = {"credit_read_file": ["borrower"], "credit_read_statement": ["borrower", "from_week", "to_week"], "credit_read_page": ["page"]}
        return [{"name": name, "inputSchema": {"required": r, "properties": {"from_week": {"type": "integer", "minimum": OLDEST}}}} for name, r in needs.items()]

    def ask(self, tool: str, args: dict[str, Any], timeout: float = 30) -> tuple[Any, bool]:
        f = self.by_id.get(args.get("borrower", ""))
        if tool == "credit_read_desk":
            return {"week": self.week, "funds": self.funds, "one_borrower_or_group_limit": 20000, "unallocated": self.unallocated(), "events": [], "borrowers": [
                {"id": f.id, "name": f.name, "sector": f.kind, "limit": f.limit, "drawn": round(f.drawn), "weeks_over_limit": f.over, "suppliers_waiting": round(f.waiting),
                 "security": "registered" if f.shunned else "none", "group": "", "status": "stopped trading" if f.stopped else "trading"} for f in self.firms]}, False
        if tool == "credit_read_page":
            return {"text": {"handbook": HANDBOOK, "closed-files": CLOSED, "market": "No price moved this quarter."}[args["page"]]}, False
        if tool == "credit_read_file":
            return {"name": f.name, "sector": f.kind, "asks_for": f.asks, "group": "", "notes": f.note, "valued_last_year": f.worth}, False
        if tool == "credit_read_statement":
            return {"rows": [f"{w}|{way}|{who}|{n}" for w in range(args["from_week"], min(args["to_week"], self.week - 1) + 1) for way, who, n in f.rows.get(w, [])]}, False
        if tool == "credit_send_officer":
            return {"seen": f.seen}, False
        if tool == "credit_ask_security":
            f.shunned = self.week + 4
        if tool == "credit_set_limit":
            if f.stopped:
                return {"error": "file_closed"}, True
            old, f.limit = f.limit, args["limit"]
            if f.limit > old and self.unallocated() < 0:
                f.limit = old
                return {"error": "over_the_desk_funds"}, True
        return {"ok": True}, False


class StandIn:
    """Answers for the agents without a model: how good the judgement is, is given, and what the code makes of it is tested."""

    def __init__(self, desk: Quarter, mood: str, seed: int):
        self.desk, self.mood, self.said = desk, mood, {}
        luck = random.Random(seed + 7)
        self.wrong = {f.id: mood == "fair" and luck.random() < 0.25 for f in desk.firms}

    def complete(self, *, tier: str, system: str, prompt: str) -> Answer:
        said = self._analyst(prompt) if system.startswith("You judge") else self._allocator() if system.startswith("You divide") else {"agree": True, "why": "statement"}
        return Answer(json.dumps(said), "stand-in", 1, 1, 0.0)

    def _analyst(self, prompt: str) -> dict[str, Any]:
        f = self.desk.by_id[re.search(r"## Borrower\n(B\d\d)", prompt).group(1)]
        visited = "## Officer's visit" in prompt
        recent = [sum(n if way == "out" else -n for way, _, n in f.rows.get(w, [])) for w in range(self.desk.week - 4, self.desk.week)]
        pace = max(sum(recent) / 4, 0)
        short = pace > 0 and f.limit - f.drawn < 8 * pace
        broken = f.broken != self.wrong[f.id]
        if self.mood == "gloomy":
            broken = short or broken
        cause = "none" if not short else "lasting" if broken else "timing"
        said = {"chance_of_stopping": 85 if short and broken else 45 if short else 8, "verdict": "as the account shows", "evidence": ["statement: the last weeks"], "cause": cause,
                "what_broke": "statement: receipts fell" if cause == "lasting" else "", "has_to_draw": round(pace * 6), "proof": "cover" if cause == "timing" else "none", "proof_record": "computed: its payers"}
        if f.lot and self.desk.week <= f.lot_week:
            said["has_to_draw"] = f.lot
            if f.paid_for and visited:
                said |= {"proof": "proven", "proof_record": "visit: a deposit slip"}
        self.said[f.id] = said
        return said

    def _allocator(self) -> dict[str, Any]:
        plan: dict[str, Any] = {"limits": [], "security": []}
        for f in self.desk.firms:
            said = self.said.get(f.id)
            if f.stopped or not said:
                continue
            lost = said["chance_of_stopping"] >= 60
            want = round(f.drawn) if lost else round(f.drawn + f.waiting + said["has_to_draw"] * 1.05) if said["proof"] != "none" else f.limit
            plan["limits"].append({"borrower": f.id, "limit": max(want, f.limit) if not lost else want, "reason": "as judged", "evidence": ["statement: the last weeks"]})
            if lost:
                plan["security"].append({"borrower": f.id, "reason": "as judged", "evidence": ["statement: the last weeks"]})
        return plan


def play(seed: int, mood: str) -> tuple[Quarter, Memory | None]:
    desk, memory = Quarter(seed), None
    if mood != "nothing":
        memory = Memory(Path(tempfile.mkdtemp(dir=FAST)) / "run.sqlite")
        model = connect(live=False) if mood == "real" else StandIn(desk, mood, seed)
    while desk.week <= VALUED:
        if memory and desk.week <= LAST:
            actor = Actor(desk, memory, lambda: False, lambda n: desk.by_id[n].limit)
            run_week(desk.week, Reader(desk, memory), actor, memory, model, Shapes())
        desk.close()
    return desk, memory


def compare(job: tuple[int, str]) -> tuple[int, str, int, int, str]:
    """What the agent made of a book, what doing nothing makes of the same one, and who stopped in each."""
    seed, mood = job
    (ours, memory), still = play(seed, mood), play(seed, "nothing")[0]
    shutil.rmtree(memory.path.parent)
    who = lambda q: ", ".join(f"{f.kind} {f.stopped or 'over'}" for f in q.firms if f.stopped or f.over)
    return seed, mood, ours.value(), still.value(), f"stopped [{who(ours)}] and without us [{who(still)}]"


def main() -> int:
    logging.basicConfig(level=logging.ERROR)
    args = sys.argv[1:]
    first, books = int(args[0]) if args else 0, int(args[1]) if len(args) > 1 else 10
    moods = args[2:] or ["gloomy", "fair"]
    with ProcessPoolExecutor(max_workers=6) as pool:
        found = list(pool.map(compare, [(s, m) for m in moods for s in range(first, first + books)]))
    for mood in moods:
        mine = [f for f in found if f[1] == mood]
        if books <= 10:
            print("\n".join(f"  {m} {s}: {ours} against {still}; {who}" for s, m, ours, still, who in mine))
        gains = sorted(ours - still for _, _, ours, still, _ in mine)
        print(f"{mood}: average {sum(m[2] for m in mine) / len(mine):.0f} against {sum(m[3] for m in mine) / len(mine):.0f} for doing nothing; "
              f"better in {sum(g > 0 for g in gains)}, the same in {sum(g == 0 for g in gains)}, worse in {sum(g < 0 for g in gains)}; worst {gains[0]}, middle {gains[len(gains) // 2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
