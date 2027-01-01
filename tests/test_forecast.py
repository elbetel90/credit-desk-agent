"""The book played on with nothing changed, and what one move adds to it."""

import pytest

from desk.forecast import Account, Forecast, account


def firm(**over):
    return Account(**{"limit": 1_000, "drawn": 800, "opening": 1_000, "worth": 500, "out": 100.0, "pays": {"Shops": 100.0}, **over})


def ahead(**firms):
    return Forecast(firms, {n: f"{n} name" for n in firms}, week=2)


def test_a_steady_borrower_lives_and_its_idle_room_is_worth_nothing():
    found = ahead(B01=firm())
    assert found.stops("B01") == 0 and found.uses("B01") == 800
    assert found.gain("B01", 800) == 0 and found.gain("B01", 1_200) == 0


def test_one_that_loses_money_stops_after_five_weeks_over_its_limit():
    found = ahead(B01=firm(pays={"Shops": 50.0}))
    assert found.stops("B01") == 100
    # 200 of room and 125 that suppliers wait for last six weeks; the sixth week over the limit is not survived
    assert found.still[0].stops["B01"] == 2 + 6 + 5
    assert found.uses("B01") > 1_000  # its room is not idle


def test_a_cut_costs_a_borrower_that_waits_for_its_payer_the_time_it_needs():
    waits = firm(pays={}, slowed={"Bureau": (40.0, 100.0, 240.0)}, back=0.7)
    gone = firm(pays={"Shops": 40.0})
    assert ahead(B01=waits).gain("B01", 800) < 0 < ahead(B01=gone).gain("B01", 800)


def test_a_cut_is_charged_with_what_it_does_to_the_supplier():
    buyer = firm(pays={"Shops": 90.0})  # it just about lasts until the valuation
    seller = firm(pays={"B01 name": 60.0, "Shops": 40.0}, worth=5_000)
    alone, tied = ahead(B01=buyer).gain("B01", 700), ahead(B01=buyer, B02=seller).gain("B01", 700)
    assert tied < alone < 0


def test_one_payer_is_late_or_gone_for_everyone_it_pays():
    late = lambda: firm(pays={}, slowed={"Bureau": (40.0, 100.0, 240.0)}, back=0.5)
    cases = ahead(B01=late(), B02=late()).cases
    assert all(c.get(("B01", "Bureau")) == c.get(("B02", "Bureau")) for c in cases) and 0 < sum(bool(c) for c in cases) < len(cases)


@pytest.mark.parametrize("limit, fits", [(5_000, True), (1_000, False)])
def test_last_years_season_is_expected_again_and_one_too_large_for_the_limit_is_not(limit, fits):
    history = [f"{w}|{way}|{who}|100" for w in range(-59, -7) for way, who in (("in", "Shops"), ("out", "Wages"))]
    history += [f"{w}|out|Stock|900" for w in (-44, -43, -42)] + [f"{w}|in|Season buyers|1000" for w in (-38, -37, -36)]
    statement = [f"{w}|{way}|{who}|100" for w in range(-7, 2) for way, who in (("in", "Shops"), ("out", "Wages"))]
    found = ahead(B01=account({"limit": limit, "drawn": 800}, limit, 500, statement, history, 2))
    assert (found.uses("B01") >= 800 + 2_700) is fits and found.stops("B01") == 0


def test_without_a_readable_statement_no_cut_is_shown_to_help():
    found = ahead(B01=account({"limit": 1_000, "drawn": 800}, 1_000, 500, None, None, 2))
    assert found.gain("B01", 800) < found.clear("B01")
