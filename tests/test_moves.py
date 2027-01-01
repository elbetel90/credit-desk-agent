from desk import agents
from desk.gate import Borrower, Desk, Limit, Policy, check_limits, trim_groups
from desk.week import _close_room


def move(borrower, limit, **changes):
    return Limit(borrower, limit, **{"reason": "r", "evidence": ("desk",), "chance": 5, **changes})


def test_a_quoted_judgement_does_not_spoil_evidence_that_names_a_record():
    assert agents.cites_read(["judgement: 80%", "statement: falling"], {"statement"})
    assert not agents.cites_read(["judgement: 80%"], {"statement"})


def test_a_larger_step_needs_the_challenger_and_a_low_chance():
    desk = Desk(10_000, {"B01": Borrower(1_000, 900)}, cap=9_000)
    assert not check_limits(desk, [move("B01", 1_400, challenged=True)])[1]
    assert check_limits(desk, [move("B01", 1_400, challenged=True, chance=40)])[1]
    assert check_limits(desk, [move("B01", 1_400)])[1]


def test_a_group_over_the_central_bank_limit_gives_up_unused_room_only():
    desk = Desk(10_000, {"B01": Borrower(1_000, 1_500, group="G"), "B02": Borrower(1_000, 600, group="G")}, cap=2_300)
    assert [(m.borrower, m.limit) for m in trim_groups(desk, [move("B01", 1_000), move("B02", 1_000)])
            if m.borrower == "B02"] == [("B02", 800)]


def test_a_failing_borrower_with_a_lasting_cause_keeps_no_unused_room():
    desk = Desk(10_000, {"B01": Borrower(1_000, 700), "B02": Borrower(1_000, 700)}, cap=9_000)
    said = {n: {"chance_of_stopping": 80, "cause": c, "evidence": ["desk"]} for n, c in (("B01", "lasting"), ("B02", "timing"))}
    assert [(m.borrower, m.limit) for m in _close_room(desk, [], said, Policy())] == [("B01", 700)]
