"""The plan for the whole book: who is served, who pays for it, and when nothing is done."""

from test_forecast import firm

from desk.diagnosis import GONE, LATE, Signs, Slowed
from desk.plan import Planner
from desk.week import _new_trade


def planner(funds, week=2, **firms):
    return Planner(firms, {n: f"{n} name" for n in firms}, week, funds, 20_000)


def test_when_nothing_is_wrong_every_limit_stays():
    plan = planner(3_000, B01=firm(), B02=firm()).best()
    assert plan.limits == {"B01": 1_000, "B02": 1_000} and plan.value == plan.still


def test_room_of_one_that_is_lost_pays_for_one_that_waits():
    lost = firm(pays={}, slowed={"Shut": Slowed(GONE, 0, 100, 300, 0.05, 0, -2)}, limit=3_000, drawn=1_000, opening=3_000)
    waits = firm(pays={}, slowed={"Bureau": Slowed(LATE, 20, 100, 240, 0.95, 40, 0)}, worth=5_000)
    plan = planner(4_000, B01=lost, B02=waits).best()
    assert plan.limits["B01"] < 3_000 and plan.caps["B02"] > 1_000 and plan.stops["B02"] < plan.stops_still["B02"] and plan.value > plan.still


def test_room_that_a_sound_one_will_need_is_never_lent():
    shop = firm(limit=3_000, drawn=300, opening=3_000, season={8: 1_200, 9: 1_200}, sales={12: 1_300, 13: 1_300})
    waits = firm(pays={}, slowed={"Bureau": Slowed(LATE, 20, 100, 240, 0.95, 40, 0)}, worth=5_000)
    plan = planner(4_000, B01=shop, B02=waits).best()
    assert plan.limits["B01"] >= 2_700 and plan.stops["B01"] == 0


def test_a_desk_over_its_funds_does_not_cut_into_what_a_sound_one_will_need():
    shop = firm(limit=3_000, drawn=300, opening=3_000, season={8: 1_200, 9: 1_200}, sales={12: 1_300, 13: 1_300})
    plan = planner(2_500, B01=shop, B02=firm(pays={"Shops": 50.0})).best()
    assert plan.limits["B01"] >= 2_700


def test_a_plan_stays_within_the_funds():
    firms = {f"B{n:02}": firm(pays={"Shops": 60.0}, worth=4_000) for n in range(1, 5)}
    plan = planner(4_100, **firms).best()
    assert sum(max(plan.limits[n], a.drawn) for n, a in firms.items()) <= 4_100


def test_every_planned_limit_is_a_whole_amount():
    shop = firm(limit=3_000, drawn=300, opening=3_000, season={8: 1_200.4, 9: 1_200.4}, sales={12: 1_300, 13: 1_300})
    for funds in (2_500, 3_333, 4_000):
        assert all(type(n) is int for n in planner(funds, B01=shop, B02=firm(pays={"Shops": 50.0})).best().limits.values())


def test_after_the_last_decision_nothing_can_be_mended_so_the_last_limits_have_to_last():
    runs_out = firm(pays={"Shops": 89.0}, worth=3_000, limit=800, opening=1_000)
    plan = planner(5_000, week=13, B01=runs_out).best()
    assert plan.limits["B01"] >= 800 + 13 * 11 and plan.stops["B01"] == 0


def test_new_trade_is_offered_a_step_only_when_a_main_customer_is_lost():
    left = firm(signs=Signs(firm().signs.pays, firm().signs.costs, leaving={"Builder": (20.0, 100.0)}))
    _new_trade(left, 1_600, {}, [], 2)
    assert (left.venture, left.tried, left.works) == (600, False, 0.5)
    account = lambda party: {"rows": ["0|out|Goods|100", "1|out|Goods|100", f"2|out|{party}|50"]}
    _new_trade(left, 1_600, {"proof": "early"}, [2], 3, account("Cash withdrawals, office"))
    assert left.venture == 0  # drawn as cash, whatever the analyst makes of it
    _new_trade(left, 1_600, {}, [2], 3, account("Vans and drivers"))
    assert left.works > 0.5 and left.wait == 3
    _new_trade(left, 1_600, {"proof": "none"}, [2], 5)
    assert left.venture == 0  # its account had the time to show new trade, and did not: no more money for it
    sound = firm()
    _new_trade(sound, 1_600, {}, [], 2)
    assert not sound.venture


def exporter(**over):
    return firm(limit=1_300, drawn=800, lots={2: 1_000, 3: 1_000, 4: 1_000}, committed=True, worth=900, **over)


def test_lots_a_buyer_paid_towards_get_idle_funds_even_for_a_small_gain():
    plan = planner(9_000, B01=exporter(), B02=firm(drawn=5_000, limit=5_200, opening=5_200)).best()
    assert plan.limits["B01"] >= 800 + 1_300 and plan.limits["B02"] == 5_200


def test_without_idle_funds_or_a_buyer_lots_get_nothing():
    other = lambda: firm(drawn=5_000, limit=5_200, opening=5_200)
    assert planner(6_500, B01=exporter(), B02=other()).best().limits["B01"] <= 1_500
    unproven = exporter()
    unproven.committed = False
    assert planner(9_000, B01=unproven, B02=other()).best().limits["B01"] == 1_300


def test_one_that_buys_in_whole_lots_keeps_room_for_the_next_one():
    mill = firm(limit=2_600, drawn=1_500, opening=2_600)
    mill.signs.whole.add("Goods")
    mill.signs.costs["Goods"].level, mill.signs.pays["Shops"].level = 1_000, 1_000
    waits = firm(pays={}, slowed={"Bureau": Slowed(LATE, 20, 100, 240, 0.95, 40, 0)}, worth=5_000)
    assert planner(3_500, B01=mill, B02=waits).best().limits["B01"] >= 2_100


def test_nobody_is_offered_far_more_than_it_asked_for():
    sinking = lambda asked: firm(pays={"Shops": 40.0}, worth=9_000, asked=asked)
    assert planner(9_000, week=11, B01=sinking(0)).best().limits["B01"] <= 1_250
    assert planner(9_000, week=11, B01=sinking(1_500)).best().limits["B01"] <= 1_500
