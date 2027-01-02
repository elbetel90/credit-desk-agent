"""Troubles that look alike in one week, told apart by how the money moves."""

import pytest

from desk.diagnosis import GONE, LATE, UNSEEN, WEAK, prices, read, tell_apart, whole_lots


def listed(*flows, first=-59, last=2):
    """Each flow: way, party, and what it pays in a week."""
    return [f"{w}|{way}|{who}|{round(n)}" for way, who, pays in flows for w in range(first, last) if (n := pays(w) if callable(pays) else pays)]


TRADE = (("in", "Shops", 100), ("out", "Goods", 250))


@pytest.mark.parametrize("here, elsewhere, kind", [
    (20, lambda w: 30, LATE), (20, lambda w: 30 if w < -3 else 0, WEAK), (0, lambda w: 30 if w < -3 else 0, GONE), (20, None, UNSEEN)])
def test_a_payer_that_broke_off_is_looked_for_on_the_other_accounts(here, elsewhere, kind):
    mine = listed(*TRADE, ("in", "Bureau", lambda w: 200 if w < -3 else here))
    others = listed(*TRADE, *([("in", "Bureau", elsewhere)] if elsewhere else []))
    signs = {"B01": read(mine, None, 2), "B02": read(others, None, 2)}
    tell_apart(signs, {"B01": mine, "B02": others}, 2)
    slow = signs["B01"].slowed["Bureau"]
    assert (slow.kind, slow.since, slow.usual) == (kind, -3, 200) and not signs["B01"].leaving


def test_what_a_payer_paid_others_before_it_broke_off_does_not_make_it_late():
    mine = listed(*TRADE, ("in", "Bureau", lambda w: 200 if w < -3 else 20))
    others = listed(*TRADE, ("in", "Bureau", lambda w: 140 if w < -3 and w % 2 == 0 else 0))
    signs = {"B01": read(mine, None, 2), "B02": read(others, None, 2)}
    tell_apart(signs, {"B01": mine, "B02": others}, 2)
    assert signs["B01"].slowed["Bureau"].kind == WEAK


@pytest.mark.parametrize("week", [2, 5, 8])
def test_a_long_silence_does_not_become_the_usual_sum(week):
    short = listed(*TRADE, ("in", "Bureau", lambda w: 200 if w < -3 else 20), first=-7, last=week)
    assert read(short, None, week).slowed["Bureau"].usual == 200


def test_a_customer_that_fades_over_a_year_is_leaving_and_not_late():
    signs = read(listed(*TRADE, ("in", "Builder", lambda w: max(300 - 4.5 * (w + 59), 0))), None, 2)
    assert "Builder" in signs.leaving and not signs.slowed
    assert signs.costs["Goods"].slope < 0  # the business will buy less, before its account shows it


def test_trade_that_shrinks_by_itself_and_sums_that_go_round():
    signs = read(listed(("in", "Counter", lambda w: 300 - 1.5 * (w + 59)), ("out", "Goods", 250)), None, 2)
    assert "Counter" in signs.shrinking and not signs.leaving
    signs = read(listed(*TRADE, ("in", "Partner", 500), ("out", "Partner", 510)), None, 2)
    assert signs.round_trip["Partner"] > 0.8


def test_a_single_step_down_is_not_a_trend():
    assert read(listed(*TRADE, ("in", "Shop", lambda w: 580 if w < -6 else 531 + w)), None, 2).pays["Shop"].slope == 0


def test_one_missed_week_is_not_a_payer_that_broke_off():
    assert not read(listed(*TRADE, ("in", "Shop", lambda w: 0 if w == 1 else 200)), None, 2).slowed


def test_a_season_is_expected_and_a_purchase_far_above_its_trade_is_made_only_with_room():
    near = lambda first, n: lambda w: n if first <= w < first + 3 else 0
    small = read(listed(*TRADE, ("out", "Stock", near(-46, 300)), ("in", "Schools", near(-42, 320))), None, 2)
    assert list(small.season) == [6, 7, 8] and not small.lots
    large = read(listed(*TRADE, ("out", "Growers", near(-46, 2_000)), ("in", "Buyer", near(-40, 2_300))), None, 2)
    assert list(large.lots) == [6, 7, 8] and not large.season


def test_what_the_desk_itself_says_of_lots_and_prices_is_read():
    assert {"coffee", "crude"} <= whole_lots("Interest is 0.35%. Coffee and crude oil are bought in whole lots: one that does not fit is skipped.")
    words, by = prices({"text": "Crude oil, price by week", "prices": [{"week": 2, "index": 100}, {"week": 4, "index": 80}]}, 2)
    assert "crude" in words and by == {2: 1.0, 4: 0.8} and prices("No price moved.", 2) == (set(), {})
    bought = listed(("in", "Shops", 300), ("out", "Crude oil", lambda w: 0 if w in (-4, -1) else 200))
    signs = read(bought, None, 2, in_lots={"crude"})
    assert signs.whole == {"Crude oil"} and signs.costs["Crude oil"].level == 200  # one lot, not the average with the gaps


def test_what_cannot_be_read_shows_no_trouble():
    assert not read(None, None, 2).told()


def test_a_payer_that_came_back_counts_at_its_usual_sum():
    paid = lambda w: 200 if w < -3 else 20 if w < 5 else 1_200 if w == 5 else 200
    for week in (6, 7):
        assert read(listed(*TRADE, ("in", "Bureau", paid), last=week), None, week).pays["Bureau"].level == 200


def test_an_advance_for_the_season_is_read_from_the_account():
    season = lambda ahead: read(listed(*TRADE, ("out", "Growers", lambda w: 2_000 if -46 <= w < -43 else 0), ("in", "Buyer", lambda w: 2_300 if -40 <= w < -37 else ahead if w == 0 else 0)), None, 2)
    assert season(800).advance and not season(0).advance
    assert any("paid an advance" in s for s in season(800).told())


def test_a_payer_that_is_silent_is_gone_whatever_is_said_of_timing():
    mine = listed(*TRADE, ("in", "Bureau", lambda w: 200 if w < -3 else 0))
    signs = {"B01": read(mine, None, 2)}
    tell_apart(signs, {"B01": mine}, 2, {"B01": {"cause": "timing"}})
    assert signs["B01"].slowed["Bureau"].kind == GONE and signs["B01"].slowed["Bureau"].back <= 0.1


def test_trade_taken_over_from_a_stopped_customer_is_counted_once():
    from desk.diagnosis import Signs, read, sold_elsewhere

    rows_to = lambda last: {"rows": [f"{w}|in|Buyer|100" for w in range(-7, 5)] + [f"{w}|in|Counter|{200 if w < 8 else 270}" for w in range(-7, last)] + [f"{w}|out|Goods|290" for w in range(-7, last)]}
    early, late = read(rows_to(6), None, 6, {"Buyer"}), read(rows_to(11), None, 11, {"Buyer"})
    sold_elsewhere(early, rows_to(6), 6, {"Buyer": 5}, {"Buyer"}, 3)
    sold_elsewhere(late, rows_to(11), 11, {"Buyer": 5}, {"Buyer"}, 3)
    assert early.pays["Buyer"].level == 100 and early.pays["Counter"].level == 200  # the forecast says what part comes back
    assert late.pays["Buyer"].level == 0 and late.pays["Counter"].level == 270  # the account shows it


def test_what_a_first_step_was_spent_on_is_read_from_the_account():
    from desk.diagnosis import spent_on

    account = lambda *new: {"rows": ["0|out|Goods|100", "1|out|Goods|100", *new]}
    assert spent_on(account(), 1, 3) is None
    assert spent_on(account("2|out|Delivery vans and drivers|90"), 1, 3) is True
    assert spent_on(account("2|out|Cash withdrawals, head office|90"), 1, 3) is False


def test_papers_the_payer_signed_count_for_more_than_silence_elsewhere_and_unsigned_ones_for_less():
    from desk.diagnosis import OVERDUE, Signs, Slowed, UNSEEN, tell_apart

    def back(papers, week=2):
        signs = {"B01": Signs(slowed={"Bureau": Slowed(UNSEEN, 20, 100, 240, 0.45, 40, -3)})}
        tell_apart(signs, {"B01": {"rows": ["1|in|Bureau|20"]}}, week, {"B01": {"papers": papers}})
        return signs["B01"].slowed["Bureau"].back

    assert back("confirmed") > 0.9 > back(None) > back("unconfirmed") and back("confirmed", -3 + OVERDUE + 1) == back(None)
