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
