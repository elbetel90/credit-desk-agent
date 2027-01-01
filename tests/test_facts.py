from desk.facts import facts


def statement(weeks, payer, supplier=100, extra=()):
    rows = [f"{w}|in|Buyer|{payer(w)}" for w in weeks] + [f"{w}|out|Supplier|{supplier}" for w in weeks]
    return [{"rows": rows[: len(rows)]}, {"rows": list(extra)}]


def test_a_fading_payer_and_the_room_left_are_worked_out():
    found = facts(statement(range(-3, 5), lambda w: 200 if w < 1 else 50), limit=1_000, drawn=800)
    assert found["weekly_surplus"] == [-50, 100] and found["weeks_of_room"] == 4.0
    assert found["payers_fading_or_gone"] == ["Buyer: 50 a week, was 200"]


def test_new_money_out_and_money_both_ways_are_named():
    found = facts(statement(range(-3, 5), lambda w: 200, extra=["4|out|Head office cash|500", "3|out|Buyer|20"]))
    assert "Head office cash: 500" in found["new_payments_out"] and found["paid_both_ways"] == ["Buyer"]


def test_too_little_to_compare_says_nothing():
    assert facts([{"rows": ["1|in|Buyer|5"]}]) == {} and facts({"said": "x"}) == {}


def test_a_payer_who_pays_now_and_then_is_not_called_gone():
    found = facts(statement(range(-7, 5), lambda w: 100, extra=["-6|in|Exporter|900"]))
    assert "payers_fading_or_gone" not in found and found["irregular_payers"] == ["Exporter: paid in 1 of the 8 earlier weeks, 0 since"]


def test_what_was_drawn_in_earlier_weeks_follows_from_what_is_drawn_now():
    from desk.facts import recent_need
    statement = ["1|out|Supplier|500", "2|in|Buyer|400", "3|out|Supplier|50"]
    assert recent_need(statement, week=4, drawn=1_000) == 1_350  # 950 after week 1, 1350 before week 2
    assert recent_need(statement, week=4, drawn=1_000, waiting=600) == 1_600
    assert recent_need(None, week=4, drawn=1_000) == 1_000
    assert recent_need(["1|in|Buyer|900"], week=12, drawn=100) == 100  # too long ago to count


def test_the_same_weeks_a_year_ago_show_what_is_coming():
    from desk.facts import season
    flat = [f"{w}|{way}|X|100" for w in range(-59, -7) for way in ("in", "out")]
    assert season(flat, 5) == {"most_extra_drawn": 0}
    buys = flat + ["-45|out|Publisher|900", "-41|in|Parents|950"]  # a year before weeks 7 and 11
    assert season(buys, 5) == {"most_extra_drawn": 900, "starts_in_weeks": 2, "extra_drawn_in_the_next_4_weeks": 900, "reached_in_weeks": 3, "came_back_within_these_weeks": 950}
    assert season([], 5) == {} and season(["-7|in|X|1"], 5) == {}


def test_a_payer_that_was_slow_before_and_came_back_is_told_from_one_that_never_was():
    from desk.facts import slowed_before
    pays = lambda slow: [f"{w}|in|Council|{5 if w in slow else 100}" for w in range(-59, -7)]
    assert "in 2 of 13" in slowed_before(pays(range(-51, -43)), "Council") and "came back after 2" in slowed_before(pays(range(-51, -43)), "Council")
    assert slowed_before(pays(()), "Council").startswith("never")


def test_a_fading_payer_is_looked_up_in_the_other_statements():
    from desk.facts import LATE, depended_on, links
    fades = [f"{w}|in|Roads Office|{900 if w < 1 else 100}" for w in range(-7, 5)]
    other = [f"{w}|in|{p}|300" for w in range(-7, 5) for p in ("Roads Office", "Mender")]
    alone = [f"{w}|in|Water Office|{900 if w < 1 else 100}" for w in range(-7, 5)]
    names = {"B01": "Mender", "B02": "Mill", "B03": "Digger"}
    books = {"B01": fades + [f"{w}|out|Mill|300" for w in range(-7, 5)], "B02": other, "B03": alone}
    found = links(books, names, {"B01", "B02", "B03"}, {"B01": 2})
    assert found["B01"]["fading_payers_and_our_other_borrowers"] == ["Roads Office: LATE HERE, STILL PAYING OTHERS. Here 100 a week, was 900; another borrower 300, was 300"]
    assert found["B03"]["fading_payers_and_our_other_borrowers"][0].startswith("Water Office: pays no other borrower")
    assert LATE in found["B01"] and LATE not in found["B03"]
    assert found["B02"]["customers_who_also_borrow_here"] == ["Mender: 300 a week, was 300; the bank registered security on it in week 2"]
    assert depended_on(books, names, {"B01", "B02", "B03"}) == {"B01"} and depended_on(books, names, {"B01", "B03"}) == set()


def test_a_payer_that_pays_everyone_less_is_called_weak_and_not_late():
    from desk.facts import LATE, WEAK, links
    fades = lambda full: [f"{w}|in|Office|{full if w < 1 else full // 5}" for w in range(-7, 5)]
    found = links({"B01": fades(900), "B02": fades(400)}, {"B01": "One", "B02": "Two"}, {"B01", "B02"})
    assert WEAK in found["B01"] and LATE not in found["B01"]
