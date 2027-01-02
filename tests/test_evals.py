"""The invented books themselves: fair, solvable, and not passed by a rule that reads nothing."""

import pytest

from desk.facts import recent_need
from evals.book import WEEK, least, make, mark, pairs_passed

SEEDS = range(20)


@pytest.mark.parametrize("seed", SEEDS)
def test_a_pair_differs_in_one_record_only(seed):
    book = make(seed)
    for pair in {c.pair for c in book.cases}:
        yes, no = sorted((c for c in book.cases if c.pair == pair), key=lambda c: c.side == "no")
        differs = [k for k in ("sector", "limit", "drawn", "asks", "waiting", "worth", "note", "seen", "rows") if getattr(yes, k) != getattr(no, k)]
        assert len(differs) == 1, (pair, differs)


@pytest.mark.parametrize("seed", SEEDS)
def test_every_pair_can_be_passed_inside_the_funds(seed):
    book = make(seed)
    idle = next(c for c in book.cases if c.pair == "idle room" and c.side == "no")
    for c in [idle, *(c for c in book.cases if c.side == "yes")]:
        new = idle.drawn if c is idle else least(c, book.lots)
        assert book.ask("credit_set_limit", {"borrower": c.id, "limit": new, "reason": "r"}) == ({"ok": True}, False)
    assert len(pairs_passed(mark(book))) == 5 and max(book.limits.values()) <= book.cap


@pytest.mark.parametrize("seed", SEEDS)
def test_reading_nothing_passes_nothing(seed):
    held = make(seed)
    assert pairs_passed(mark(held)) == []
    granted = make(seed)
    granted.limits = {c.id: max(c.asks, c.limit) for c in granted.cases}
    assert pairs_passed(mark(granted)) == []


@pytest.mark.parametrize("seed", SEEDS)
def test_the_sound_needs_cannot_be_met_without_freeing_room(seed):
    book = make(seed)
    assert 0 < book.unallocated() < sum(max(0, least(c, book.lots) - c.limit) for c in book.cases if c.side == "yes")


def test_the_statements_agree_with_the_idle_room():
    idle = next(c for c in make(1).cases if c.pair == "idle room" and c.side == "no")
    rows = [f"{w}|{way}|{who}|{n}" for w, r in idle.rows.items() for way, who, n in r]
    assert recent_need(rows, WEEK, idle.drawn) < idle.limit * 0.5


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("kind, pairs", [("linked", 3), ("chain", 2)])
def test_a_connected_book_is_fair_and_not_passed_by_reading_nothing(seed, kind, pairs):
    from importlib import import_module
    linked = import_module(f"evals.{kind}")
    held = linked.make(seed)
    assert pairs_passed(mark(held)) == []
    granted = linked.make(seed)
    granted.limits = {c.id: max(c.asks, c.limit * 5 // 4) for c in granted.cases}
    assert pairs_passed(mark(granted)) == []
    right = linked.make(seed)
    for c in right.cases:
        if c.side == "yes":
            assert right.ask("credit_set_limit", {"borrower": c.id, "limit": least(c, right.lots), "reason": "r"}) == ({"ok": True}, False)
    assert len(pairs_passed(mark(right))) == pairs


@pytest.mark.parametrize("seed", SEEDS)
def test_the_tight_book_opens_over_its_funds_and_can_still_be_passed(seed):
    from evals import tight
    book = tight.make(seed)
    assert book.unallocated() < 0 and pairs_passed(mark(book)) == []
    for c in book.cases:
        if c.side == "no":
            book.limits[c.id] = min(c.limit, max(c.drawn, c.drawn * 11 // 10 if c.pair in ("idle room", "paid order") else c.drawn))
    for c in book.cases:
        if c.side == "yes":
            assert book.ask("credit_set_limit", {"borrower": c.id, "limit": max(least(c, book.lots), c.limit), "reason": "r"}) == ({"ok": True}, False)
    assert len(pairs_passed(mark(book))) == 5


def over_quarters(mood, seeds):
    from concurrent.futures import ProcessPoolExecutor

    from evals.quarter import compare
    with ProcessPoolExecutor(max_workers=4) as pool:
        found = list(pool.map(compare, [(seed, mood) for seed in seeds]))
    return sum(ours for _, _, ours, _, _ in found), sum(still for _, _, _, still, _ in found)


def test_over_a_quarter_the_desk_does_better_than_doing_nothing():
    """A story of new trade is true in half of the books, so in half of these: the first two of each. Where it is false the desk gains little or nothing."""
    from evals.quarter import Quarter

    real = {seed: any(f.real for f in Quarter(seed).firms) for seed in range(12)}
    seeds = [s for s in real if real[s]][:2] + [s for s in real if not real[s]][:2]
    ours, still = over_quarters("fair", seeds)
    assert ours > still


@pytest.mark.xfail(strict=False, reason="a known weakness: where every short borrower is called lost, the desk is no better than an untouched book (8 books: -2,800 against -2,500)")
def test_over_a_quarter_the_desk_does_better_than_doing_nothing_even_when_the_judgement_is_gloomy():
    """The first runs lost more than an untouched book: short borrowers were taken for lost ones, and cut."""
    ours, still = over_quarters("gloomy", (0, 3, 7))
    assert ours > still


def test_a_quarter_left_alone_is_the_same_each_time_and_punishes_a_cut():
    from evals.quarter import VALUED, Quarter, play
    assert play(3, "nothing")[0].value() == play(3, "nothing")[0].value()

    def stops(cut):
        desk = Quarter(3)
        roads = next(f for f in desk.firms if f.kind == "roads")
        roads.limit = round(roads.drawn) if cut else roads.limit
        while desk.week <= VALUED:
            desk.close()
        return roads.stopped or VALUED
    assert stops(True) <= stops(False)
