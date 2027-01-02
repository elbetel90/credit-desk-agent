"""One borrower, or a few, played on to the valuation."""

from desk.diagnosis import LATE, Flow, Signs, Slowed
from desk.forecast import VENTURE, Account, outcomes, play


def firm(out=100.0, pays=None, slowed=None, **over):
    extra = {k: over.pop(k) for k in ("season", "sales", "lots") if k in over}
    signs = Signs({p: Flow(n) for p, n in (pays if pays is not None else {"Shops": 100.0}).items()}, {"Goods": Flow(out)}, slowed or {}, **extra)
    return Account(**{"limit": 1_000, "drawn": 800, "opening": 1_000, "worth": 500, "signs": signs, **over})


def still(returned=None, week=2, **firms):
    return play(firms, {n: f"{n} name" for n in firms}, week, returned or {})


def test_a_steady_borrower_lives_and_one_that_loses_money_stops_in_its_fifth_week_over():
    assert not still(B01=firm()).stops
    # 200 of room and 125 that suppliers wait for last six weeks; the fifth week over the limit is the last
    assert still(B01=firm(pays={"Shops": 50.0})).stops == {"B01": 2 + 6 + 4}


def test_a_late_payer_saves_a_borrower_when_it_comes_in_time():
    waits = lambda: firm(pays={}, slowed={"Bureau": Slowed(LATE, 40, 100, 240, 0.85, 80, -2)})
    assert still({("B01", "Bureau"): 9}, B01=waits()).stops == {} and "B01" in still(B01=waits()).stops


def test_a_supplier_loses_what_its_customer_cannot_pay():
    buyer = lambda gets: firm(pays={"Shops": gets}, signs=Signs({"Shops": Flow(gets)}, {"B02 name": Flow(100.0)}))
    seller = lambda: firm(pays={"B01 name": 100.0})
    well, ill = still(B01=buyer(100.0), B02=seller()), still(B01=buyer(40.0), B02=seller())
    assert not well.stops and ill.stops["B02"] > ill.stops["B01"]


def test_a_lot_is_bought_only_when_it_fits_and_skipping_costs_worth():
    lots = lambda limit: firm(limit=limit, lots={3: 1_000}, committed=True, worth=900)
    assert still(B01=lots(3_000)).value - still(B01=lots(1_000)).value > 500


def test_one_that_still_loses_money_at_the_end_is_worth_nothing():
    found = still(B01=firm(pays={"Shops": 70.0}, limit=9_000))
    assert not found.stops and found.lost == {"B01"} and found.value < 0


def test_money_that_only_goes_round_is_no_trade():
    circle = firm()
    circle.signs.round_trip["Shops"] = 0.5
    assert still(B01=circle).lost == {"B01"}


def test_limits_follow_needs_within_the_funds_and_a_floor_is_kept():
    firms = {"B01": firm(pays={"Shops": 50.0}), "B02": firm(drawn=200)}
    names = {n: n for n in firms}
    free = play(firms, names, 2, {}, {"B01": 9_000, "B02": 1_000}, 1_800, ["B01", "B02"])
    kept = play(firms, names, 2, {}, {"B01": 9_000, "B02": 1_000}, 1_800, ["B01", "B02"], floors={"B02": 900})
    assert free.peak["B01"] > 1_200 and free.first["B02"] < 900 <= kept.first["B02"]


def test_the_next_step_of_new_trade_is_paid_only_when_the_first_one_works():
    new = firm(pays={"Shops": 90.0}, venture=1_000, asks=2_000)
    spent = lambda works: play({"B01": new}, {"B01": "x"}, 2, {("B01", VENTURE): 0.3} if works else {}, {"B01": 9_000}, 9_000).peak["B01"]
    assert spent(True) > spent(False) + 300


def test_one_payer_is_late_or_gone_for_everyone_it_pays():
    late = lambda: firm(pays={}, slowed={"Bureau": Slowed(LATE, 40, 100, 240, 0.5, 80, -2)})
    cases = outcomes({"B01": late(), "B02": late()}, 2)
    assert all(c.get(("B01", "Bureau")) == c.get(("B02", "Bureau")) for c in cases) and 0 < sum(("B01", "Bureau") in c for c in cases) < len(cases)


def test_lending_more_does_not_make_a_borrower_look_able_to_repay():
    small, large = still(B01=firm(pays={"Shops": 85.0}, limit=90_000)), still(B01=firm(pays={"Shops": 85.0}, limit=90_000, drawn=8_000))
    assert small.lost == large.lost == {"B01"}


def test_one_that_buys_in_lots_is_judged_over_some_weeks_and_not_by_the_last_one():
    mill = firm(out=500.0, pays={"Shops": 500.0}, limit=1_400, opening=1_400)
    mill.signs.whole.add("Goods")
    assert not still(B01=mill).lost


def test_a_supplier_sells_to_others_what_its_stopped_customer_took():
    buyer = firm(stopped=True, stopped_for=1, drawn=500, limit=500)
    seller = lambda limit: firm(pays={"B01 name": 50.0, "Shops": 50.0}, limit=limit, opening=1_000)
    cared, left_alone = still(B01=buyer, B02=seller(1_200)), still(B01=buyer, B02=seller(805))
    assert "B02" not in cared.stops and "B02" not in cared.lost  # with room for the gap it lives, and repays
    assert cared.value > left_alone.value and "B02" in left_alone.lost


def test_a_sound_borrower_short_in_its_season_repays_and_leaves_and_is_not_counted_as_stopped():
    found = still(B01=firm(season={3: 900, 4: 900, 5: 900}, sales={9: 1_400, 10: 1_400}))
    assert not found.stops and not found.lost and found.drawn["B01"] == 0 and found.value < 50


def test_what_was_spent_on_new_trade_is_expected_to_sell():
    from desk.forecast import VENTURE

    spent = lambda **over: firm(pays={"Shops": 60.0}, paid={1: 200.0}, works=0.9, **over)
    sells = still({("B01", VENTURE): 0.3}, B01=spent())
    assert "B01" in still(B01=spent()).stops and not sells.stops and not sells.lost
    assert "B01" in still({("B01", VENTURE): 0.3}, B01=spent(counted=True)).stops  # its receipts are then in the account, and not counted twice


def test_new_trade_comes_true_as_often_as_its_chance_says():
    for works in (0.5, 0.9):
        cases = outcomes({"B01": firm(venture=1_000, asks=2_000, works=works)}, 1)
        assert sum(("B01", VENTURE) in c for c in cases) == round(works * len(cases))


def test_no_more_is_lent_once_the_account_shows_no_new_trade():
    new = firm(pays={"Shops": 60.0}, venture=2_000, asks=4_000, limit=2_200, drawn=2_000)
    end = play({"B01": new}, {"B01": "x"}, 1, {}, {"B01": 9_000}, 99_000)
    assert end.stops and end.peak["B01"] < 9_000 * 0.5
