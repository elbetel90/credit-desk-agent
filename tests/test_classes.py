"""What will repay the loan decides the class."""

import pytest
from test_forecast import firm

from desk.classes import DEPENDENT, FAILING, HEALTHY, REBUILDING, SEASONAL, SLOW, TESTING, UNCLEAR, WAITING, sort
from desk.diagnosis import GONE, LATE, UNSEEN, WEAK, Flow, Signs, Slowed


def one(a, week=2, **judged):
    return sort({"B01": a}, {"B01": "B01 name"}, week, {"B01": judged})["B01"]


def waits(kind, **over):
    return firm(pays={"Shops": 40.0}, slowed={"Bureau": Slowed(kind, 20, 100, 240, 0.5, 40, -3)}, **over)


@pytest.mark.parametrize("kind, found", [(LATE, WAITING), (WEAK, FAILING), (GONE, FAILING), (UNSEEN, UNCLEAR)])
def test_a_main_payer_that_broke_off_decides_by_what_it_still_pays_others(kind, found):
    assert one(waits(kind)).kind == found


def test_one_that_waits_is_unclear_when_its_payer_is_later_than_any_that_came_back():
    assert one(waits(LATE), week=14).kind == UNCLEAR


def test_a_record_outside_the_account_settles_what_the_account_leaves_open():
    assert one(waits(UNSEEN), broke_outside=True, what_broke="visit: work ended").kind == FAILING
    assert one(firm(), broke_outside=True).kind == HEALTHY  # nothing is open here


def leaving(pays, **over):
    return firm(signs=Signs({"Shops": Flow(pays), "Builder": Flow(10.0, -1.0)}, {"Goods": Flow(100.0)}, leaving={"Builder": (10.0, 90.0)}), **over)


def test_a_small_weekly_loss_is_borne_and_a_large_one_is_not():
    assert (one(leaving(80.0)).kind, one(leaving(40.0)).kind) == (SLOW, FAILING)


def test_a_story_of_new_trade_is_tested_before_it_is_believed_or_refused():
    asks = dict(asks=2_000, venture=1_000)
    first = one(leaving(40.0, **asks))
    assert first.kind == TESTING
    assert one(leaving(40.0, **asks, tried=True, works=0.9)).kind == REBUILDING
    assert one(leaving(40.0, asks=0, venture=0)).kind == FAILING  # its account showed nothing of the step


def test_lots_need_a_buyer_who_has_paid():
    assert one(firm(lots={3: 900})).kind == SEASONAL and "no buyer" in one(firm(lots={3: 900})).why
    assert "has paid" in one(firm(lots={3: 900}, committed=True)).why


def test_one_that_lives_on_borrowers_in_trouble_depends_on_them():
    books = {"B01": firm(pays={"B02 name": 60.0, "Shops": 40.0}), "B02": waits(GONE)}
    assert sort(books, {n: f"{n} name" for n in books}, 2)["B01"].kind == DEPENDENT
