"""python -m evals.quarter [first seed] [books] [mood ...]: whole quarters on an invented desk that answers to our limits,
each beside the same quarter with nothing changed.

One week's right answer does not show what it leads to. Here a borrower that is cut runs out sooner, its supplier loses
a customer, and the book is valued 13 weeks after the last decision. The desk follows the published rules with its
own figures, drawn anew for each book: none comes from desk/forecast.py. From the practice runs it takes how trouble behaves: a late payer
catches up after about three months, one that is gone pays nobody, a supplier loses what its customers cannot pay and its costs stay, a
customer leaves over a year, sums go round, lots are bought one a week. Each story has a true and a false version. With a mood, a stand-in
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
over it stops trading. Other bills are paid even when that takes it over. Crops for export and seed oil are bought in whole lots: one that does not fit is skipped.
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
    lot: int = 0  # the size of each; one a week is bought when it fits
    lots: int = 0
    lot_week: int = 0  # the first
    paid_for: bool = False  # the buyer of the lot has paid a deposit
    broken: bool = False  # what it lost does not come back
    leaves: str = ""  # a customer that has been leaving for a year
    left: float = 0  # what it paid a year ago
    eases: float = 0.4  # the part of its costs that it can bring down once that customer is leaving
    new_trade: float = 0  # what it would spend on trade to replace it
    real: bool = False  # and whether that trade exists
    brings: float = 0.0
    spent: list[tuple[int, float]] = field(default_factory=list)
    circle: float = 0  # goes out to and comes back from one partner each week
    mill: float = 0  # one lot of seed oil bought every week, when it fits; sold the week after
    missed: list[int] = field(default_factory=list)
    elsewhere: str = ""  # an authority that pays it a little, every other week, as long as it pays anyone
    id: str = ""
    name: str = ""
    opening: int = 0
    waiting: float = 0
    over: int = 0
    stopped: int = 0
    skipped: int = 0
    part: float = 1.0  # of what its payer owes, when it pays again
    gone: bool = False  # it repaid and went to another bank
    bought: list[int] = field(default_factory=list)
    last_net: float = 0
    unpaid: float = 0  # by borrowers who let it wait
    shunned: int = 0  # the last week in which the register costs it trade
    rows: dict[int, list[tuple[str, str, int]]] = field(default_factory=lambda: defaultdict(list))


# Fitted to how the debt of such borrowers moved in the saved runs where nobody touched them, and to no score:
EASES, SHRINKS = 0.8, 0.003


class Quarter:
    """Answers as the real desk does, and lets a week pass."""

    def __init__(self, seed: int):
        self.draw, self.week, self.earned, self.visits = random.Random(seed), 1, 0.0, 0
        self.firms = self._firms()
        self.moves = self.draw.random() < 2 / 3  # two of three that were kept over their limit in their season did
        self.resold = self.draw.uniform(0.6, 0.8)  # 0.70 and 0.74 in the two saved accounts that lived to show it
        self.draw.shuffle(self.firms)
        for n, (f, name) in enumerate(zip(self.firms, self.draw.sample(NAMES, len(self.firms))), 1):
            f.id, f.name, f.opening = f"B{n:02}", f"{name} {f.kind.title()}", f.limit
        names = {f.kind: f.name for f in self.firms}
        for f in self.firms:
            f.sells = {names.get(p, p): n for p, n in f.sells.items()}
        self.by_id, self.by_name = {f.id: f for f in self.firms}, {f.name: f for f in self.firms}
        for week in range(OLDEST, 1):
            self._trade(week, past=True)
        self.funds = round(sum(max(f.limit, f.drawn) for f in self.firms) * self.draw.uniform(0.92, 0.98))  # it opens over its funds

    def _firms(self) -> list[Firm]:
        d = self.draw
        size = lambda low, high: int(round(d.uniform(low, high), -1))
        firms, alive = [], {}
        for n, chance in (("roads", 1.0), ("pipes", 0.5)):  # two that wait for a payer; not told apart by their kind
            usual, again = size(600, 900), d.random() < chance
            limit = int(usual * 7.8)
            alive[n] = again
            firms.append(Firm(n, limit, limit * d.uniform(0.67, 0.73), size(2400, 3200), {"Shop sales": usual * 0.55}, usual * 1.38,
                              f"Profit flat. Asks for more until its main payer, {n} authority, pays.", "Work on site. The certificates are approved." if again else "Work on site. The last certificate is not signed.",
                              round(limit * 1.55), f"{n.title()} authority", usual, 8 if again else 0, broken=not again, part=1.0 if n == "roads" else 0.3))
        customers = {"roads": size(400, 650), "pipes": size(400, 650), "fitter": size(450, 600), "metal": size(350, 450)}
        total = sum(customers.values()) + size(900, 1200)
        limit = int(total * 2.5)
        own = total - sum(customers.values())
        weak = d.random() < 0.5
        firms.append(Firm("merchant", limit, limit * d.uniform(0.8, 0.85), size(3800, 4500), customers | {"Counter sales": own}, total * d.uniform(0.96, 0.99),
                          "Never late. Steady profit. No request.", "Half the tills are closed." if weak else "Yard busy.", drift=own * 0.014 if weak else 0, broken=weak, elsewhere="roads"))
        left, real = size(900, 1100), d.random() < 0.5
        firms.append(Firm("fitter", int(left * 7.2), left * 7.2 * d.uniform(0.83, 0.87), size(3000, 3900), {"Small jobs": left * 0.4}, left * 1.08, "Its main customer has slowed. Asks for more to sell to small builders.",
                          "The owner shows a list of small builders.", int(left * 7.2 * 1.48), broken=not real, leaves="Tower builders", left=left, new_trade=left * 3.6, real=real, brings=d.uniform(0.45, 0.55)))
        left = size(300, 420)
        firms.append(Firm("metal", left * 15, left * 15 * d.uniform(0.78, 0.82), size(1900, 2400), {"Small jobs": left * 3}, left * 3.75, "Profit flat. No request.", "Busy. One large job has stopped.", leaves="Tower builders", left=left, eases=EASES))
        stock = size(1200, 1450)
        firms.append(Firm("season", int(stock * 4.4), stock * d.uniform(0.9, 1.0), size(1700, 2100), {"Retailers": stock * 0.85}, stock * 0.86, "No request.", season=(d.randint(5, 7), 3, stock)))
        for kind, paid in (("exporter", True), ("trader", False)):
            lot = size(1900, 2600)
            firms.append(Firm(kind, lot * 2, lot * 1.35, size(1900, 2400) if paid else size(400, 600), {"Local sales": 155}, 178, "Asks for more for the season's lots.",
                              "The contract and the slip of the buyer's deposit are in the file." if paid else "The order is not signed and no deposit was paid.", int(lot * 6.3), lot=lot, lots=5, lot_week=d.randint(2, 3), paid_for=paid, broken=not paid))
        sales = size(620, 760)
        firms.append(Firm("grocer", int(sales * 11.5), sales * 11.5 * d.uniform(0.9, 0.93), size(2800, 3400), {"Households": sales}, sales * 1.13, "Never late. Asks for more to open two branches.", "Tidy. Fewer cartons than on the stock list.",
                          int(sales * 15), drift=sales * SHRINKS, broken=True, circle=sales * 1.05))
        sales = size(1700, 1900)
        firms.append(Firm("baker", int(sales * 3.1), sales * 3.1 * d.uniform(0.85, 0.89), size(3200, 3900), {"Cafes": sales}, sales * d.uniform(0.975, 1.0)))
        lot = size(1300, 1600)
        firms.append(Firm("mill", int(lot * 3.9), lot * 3.9 * d.uniform(0.85, 0.9), size(3200, 3900), {"Shops": lot * 0.22}, lot * 0.33, "Sales up. Asks for more to keep up with orders.",
                          "Presses at full capacity.", int(lot * 6.6), mill=lot))
        self.alive = alive
        return firms

    # What a week does

    def _trade(self, week: int, past: bool = False) -> None:
        for f in self.firms:
            if f.stopped:
                continue
            money = resold = 0.0
            for payer, usual in f.sells.items():
                other = self.by_name.get(payer)
                if other and other.stopped:  # nothing for three weeks, then most of it goes over the counter
                    since = week - other.stopped
                    resold += usual * (self.resold if 4 <= since < 9 else 0.95 if since >= 9 else 0)
                    usual = 0
                fell = f.drift * (week + 24) if not other and len(f.sells) > 1 or len(f.sells) == 1 else 0
                money += self._row(f, week, "in", payer, usual * self.draw.uniform(0.97, 1.03) - max(fell, 0))
            if resold:
                money += self._row(f, week, "in", "Counter sales", resold)
            if f.payer:
                late = week >= -3 and not (f.pays_again and week >= f.pays_again)
                little = (0.2 if f.part == 1 or week < 1 else 0.08) if f.pays_again else 0.1 if week < 1 else 0
                due = f.usual * (little if late else 1 if f.part == 1 else 0.73) + (f.part * f.usual * 0.8 * (f.pays_again + 3) * 0.48 if f.pays_again and 0 <= week - f.pays_again < 2 else 0)
                money += self._row(f, week, "in", f.payer, due)
            if f.elsewhere and week % 2 == 0:
                for n in self.alive:  # the one that pays all it owes goes on paying others; the other one pays them less too
                    part = 1 if week < -3 or n == f.elsewhere else 0.3 if self.alive[n] else 0
                    if part:
                        money += self._row(f, week, "in", f"{n.title()} authority", 75 * part)
            if f.mill and week - 1 not in f.missed:
                money += self._row(f, week, "in", "Wholesale buyers", f.mill * self.draw.uniform(1.10, 1.14))
            if f.mill and past:
                self._row(f, week, "out", "Seed oil", f.mill * self.draw.uniform(0.97, 1.03))
            gone = 0.0
            if f.leaves:
                now = f.left * max(1 - (week + 59) / 62, 0)
                money += self._row(f, week, "in", f.leaves, now)
                gone = min(max(week, 0), 12) * 0.03 * f.costs * f.eases  # it buys less, and only after a while
            if f.payer and f.part < 1:  # as one saved account does whose payer cut what it pays everyone
                gone = min(max(week, 0), 12) * 0.03 * f.costs * 0.25
            if f.circle:
                money += self._row(f, week, "in", "Partner trading", f.circle)
            if f.real and not past:
                money += self._row(f, week, "in", "Small builders", sum(n for w, n in f.spent if week - w >= 3) * f.brings)
            if 0 < week <= f.shunned:
                lost = money * 0.28
                f.rows[week] = [(w, p, round(n * 0.72)) if w == "in" else (w, p, n) for w, p, n in f.rows[week]]
                money -= lost
            out, goods = 0.0, (f.costs - gone) * self.draw.uniform(0.98, 1.02)
            for seller in self.firms:  # a part of what it buys comes from another borrower
                if f.name in seller.sells:
                    out += self._row(f, week, "out", seller.name, seller.sells[f.name])
            out += self._row(f, week, "out", "Goods", (goods - out) * 0.65) + 0.0
            out += self._row(f, week, "out", "Wages", goods - out)
            if f.circle:
                out += self._row(f, week, "out", "Partner trading", f.circle * 1.02)
            at = week if week > 0 else week + 52
            first, weeks, stock = f.season
            if weeks and first <= at < first + weeks:
                out += self._row(f, week, "out", "Season stock", stock)
            if weeks and first + 4 <= at < first + 5 + weeks:  # a week longer than it bought
                money += self._row(f, week, "in", "Season buyers", stock * 0.87)
            if f.lots and past and f.lot_week <= at < f.lot_week + f.lots:
                self._row(f, week, "out", "Growers", f.lot * 0.8)
            if f.lots and past and f.lot_week + 7 <= at < f.lot_week + 7 + f.lots:
                self._row(f, week, "in", "Foreign buyer", f.lot * 0.96)
            if f.paid_for and week == 0:
                self._row(f, week, "in", "Foreign buyer", f.lot * 0.4)
            if past:
                continue
            need = f.drawn + f.waiting + out - money + f.unpaid
            f.unpaid = 0.0
            if f.lots and f.lot_week <= week < f.lot_week + f.lots:
                if need + f.lot <= f.limit:
                    need += self._row(f, week, "out", "Growers", f.lot)
                    f.bought.append(week)
                elif f.paid_for:  # one that nobody had paid towards was no loss
                    f.skipped += 1
            if f.mill:
                if need + f.mill <= f.limit:
                    need += self._row(f, week, "out", "Seed oil", f.mill)
                else:
                    f.missed.append(week)
            if week - 7 in f.bought:
                need -= self._row(f, week, "in", "Foreign buyer", f.lot * (1.19 if f.paid_for else 0.8))
            used = sum(n for _, n in f.spent)
            spend = min(f.limit - need, f.new_trade - used, f.limit - f.opening - used)  # only what was lent for it
            if f.new_trade and spend > 100:
                need += self._row(f, week, "out", "Vans and drivers" if f.real else "Cash at head office", spend)
                f.spent.append((week, spend))
            need = max(need, 0)
            before, f.waiting = f.waiting, min(max(need - f.limit, 0), f.opening / 8)
            for seller in self.firms:  # who has to wait
                if f.name in seller.sells:
                    seller.unpaid += max(f.waiting - before, 0) * 0.65
            f.last_net, f.drawn = out - money + (f.mill if f.mill else 0), need - f.waiting
            f.over = f.over + 1 if f.drawn > f.limit else 0
            self.earned += 0.0035 * f.drawn
            if f.season[1] and f.over == 3 and self.moves:  # a sound one goes to another bank instead
                f.gone, f.stopped, f.drawn, f.waiting = True, week, 0.0, 0.0
            elif f.over >= 5:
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
            if f.gone:
                continue
            if f.stopped or f.over or f.circle or f.last_net > 0.013 * max(f.drawn, f.opening) and f.drawn > 0:  # the last two cannot repay
                back = 0.38 - 0.02 * max((f.stopped or VALUED) - 4, 0) + (0.1 if f.shunned else 0)
                total -= f.drawn * (1 - max(back, 0.12))
            else:
                total += f.worth * (1 - 2 / 3 * (f.skipped / f.lots if f.lots else len(f.missed) / VALUED))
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
                 "security": "registered" if f.shunned else "none", "group": "", "status": "repaid and moved to another bank" if f.gone else "stopped trading" if f.stopped else "trading"} for f in self.firms]}, False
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
        if f.payer and visited:
            said["papers"] = "confirmed" if f.pays_again else "unconfirmed"  # plain to read, so read rightly
        if f.spent and f.real != self.wrong[f.id]:
            said |= {"proof": "early", "proof_record": "statement: vans and drivers, and small builders who pay"}
        if f.lots and self.desk.week < f.lot_week + f.lots:
            said["has_to_draw"] = f.lot * f.lots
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
    who = lambda q: ", ".join(f"{f.kind} {f.stopped or 'over'}" for f in q.firms if f.stopped or f.over) + f"; lots skipped {sum(f.skipped for f in q.firms)}, by the mill {sum(len(f.missed) for f in q.firms)}"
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
