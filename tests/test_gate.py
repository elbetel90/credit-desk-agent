from desk.gate import (Borrower, Desk, Limit, Security, check_limits, check_outlook, check_security, check_visits, fund)

DESK = Desk(funds=10_000, cap=5_000, borrowers={
    "B01": Borrower(limit=4_000, drawn=3_000, group="G"),
    "B02": Borrower(limit=4_000, drawn=1_000),
    "B03": Borrower(limit=1_000, drawn=500, group="G")})


def move(borrower, limit, **changes):
    return Limit(borrower, limit, **{"reason": "sales are steady", "evidence": ("statement B01 week 3",), "chance": 5, **changes})


FAILING = {"chance": 80, "lasting": True}  # the only kind of borrower whose limit may be cut


def why(*moves, desk=DESK):
    return [w for _, w in check_limits(desk, list(moves))[1]]


def test_the_total_may_not_pass_the_funds():
    assert why(move("B02", 5_000, proof="early"), move("B01", 4_100)) == ["over_funds"]


def test_a_reduction_frees_funds_for_an_increase_in_the_same_week():
    allowed, refused = check_limits(DESK, [move("B02", 5_000, proof="early"), move("B01", 3_000, **FAILING)])
    assert [m.borrower for m in allowed] == ["B01", "B02"] and not refused


def test_a_group_counts_together_against_the_central_bank_limit():
    assert why(move("B03", 1_100)) == ["over_central_bank_limit"]


def test_without_the_central_bank_limit_nothing_is_raised():
    unknown = Desk(DESK.funds, DESK.borrowers)
    assert why(move("B02", 4_100), desk=unknown) == ["central_bank_limit_unknown"]
    assert why(move("B02", 3_000, **FAILING), desk=unknown) == []


def test_a_large_increase_is_refused():
    assert why(move("B03", 1_300)) == ["increase_too_large_for_its_proof"]


def test_a_harsh_step_needs_the_challenger():
    assert why(move("B01", 2_000, **FAILING)) == ["harsh_step_not_challenged"]
    assert why(move("B01", 2_000, challenged=True, **FAILING)) == []


def test_a_move_needs_a_reason_and_a_record():
    assert why(move("B02", 3_900, reason=" "), move("B01", 3_900, evidence=())) == ["no_reason", "no_evidence"]
    assert check_security(DESK.borrowers, [Security("B02", "late", ())], lost={"B02"})[1][0][1] == "no_evidence"


def test_one_limit_move_for_a_borrower_in_a_week():
    assert why(move("B02", 3_900, **FAILING), move("B02", 3_800, **FAILING)) == ["second_move_this_week"]


def test_two_visits_a_week():
    allowed, refused = check_visits(DESK.borrowers, ["B01", "B01", "B02", "B03"])
    assert allowed == ["B01", "B02"] and [w for _, w in refused] == ["already_visiting", "no_visit_left"]


def test_an_outlook_names_every_borrower():
    allowed, refused = check_outlook(DESK, {"B01": 10, "B02": 101})
    assert allowed == {"B01": 10} and ("B03", "no_chance_given") in refused


def test_without_proof_a_raise_is_a_small_step():
    assert why(move("B02", 4_500)) == ["increase_too_large_for_its_proof"]
    assert why(move("B02", 4_400)) == []


def test_the_size_of_a_raise_follows_its_proof():
    desk = Desk(funds=90_000, cap=50_000, borrowers={"B01": Borrower(limit=1_000, drawn=900)})
    allowed = lambda limit, **c: not why(move("B01", limit, **c), desk=desk)
    assert allowed(1_250, proof="early") and not allowed(1_251, proof="early")
    assert allowed(1_700, proof="proven", needed=1_700) and not allowed(1_701, proof="proven", needed=1_700)
    assert allowed(2_000, proof="proven", needed=9_000) and not allowed(2_001, proof="proven", needed=9_000)


def test_room_taken_is_given_back_up_to_the_opening_limit():
    desk = Desk(funds=90_000, cap=50_000, borrowers={"B01": Borrower(limit=1_000, drawn=900, opening=3_000)})
    assert why(move("B01", 3_000), desk=desk) == [] and why(move("B01", 3_001), desk=desk) == ["increase_too_large_for_its_proof"]
    assert why(move("B01", 3_000, chance=60), desk=desk) == ["increase_too_large_for_its_proof"]


FULL = Desk(funds=10_000, cap=9_000, borrowers={"B01": Borrower(4_000, 3_900), "B02": Borrower(4_000, 1_000, need=1_500), "B03": Borrower(2_000, 500)})


def test_idle_room_pays_for_a_raise_and_no_more_is_taken_than_is_short():
    up = move("B01", 6_000, proof="proven", needed=6_000)
    moves = fund(FULL, [up], {"B01": 6_000, "B02": 1_650, "B03": 2_000})
    allowed, refused = check_limits(FULL, moves)
    assert not refused and {m.borrower: m.limit for m in allowed} == {"B01": 6_000, "B02": 2_000}
    assert fund(FULL, [], {"B02": 1_650}) == []  # nobody gives up room for nothing


def test_a_raise_that_cannot_be_paid_for_takes_nothing():
    up = move("B01", 7_000, proof="proven", needed=7_000)
    assert fund(FULL, [up], {"B02": 1_650}) == [up]
    assert why(*fund(FULL, [up], {"B02": 1_650}), desk=FULL) == ["over_funds"]


def test_the_first_increase_listed_gets_the_last_of_the_funds():
    desk = Desk(funds=8_500, cap=8_000, borrowers={"B01": Borrower(4_000, 0), "B02": Borrower(4_000, 0)})
    first, second = move("B02", 4_400), move("B01", 4_400)
    assert [m.borrower for m in check_limits(desk, [first, second])[0]] == ["B02"]
    assert [m.borrower for m in check_limits(desk, [second, first])[0]] == ["B01"]


def test_only_two_harsh_steps_are_taken():
    desk = Desk(funds=10_000, cap=5_000, borrowers={n: Borrower(limit=1_000, drawn=900) for n in ("B01", "B02", "B03")})
    cuts = [move(n, 800, challenged=True, **FAILING) for n in ("B01", "B02", "B03")]
    assert why(*cuts, desk=desk) == ["no_harsh_step_left"]
    assert [w for _, w in check_security(desk.borrowers, [Security("B01", "late", ("desk",))], harsh_left=0, lost={"B01"})[1]] == ["no_harsh_step_left"]


def test_a_stopped_borrower_is_not_moved_but_still_uses_funds():
    desk = Desk(funds=5_000, cap=5_000, borrowers={"B01": Borrower(1_000, 4_000, stopped=True), "B02": Borrower(1_000, 500)})
    assert why(move("B01", 900), move("B02", 1_100), desk=desk) == ["stopped_trading", "over_funds"]


def test_a_borrower_with_nothing_broken_keeps_its_room():
    for changes in ({}, {"chance": 80}, {"chance": 30, "lasting": True}, {"chance": None, "lasting": True}):
        assert why(move("B02", 3_000, **changes)) == ["cut_without_a_lasting_cause"]


def test_no_limit_is_cut_below_what_was_needed_lately():
    desk = Desk(funds=10_000, cap=5_000, borrowers={"B01": Borrower(limit=4_000, drawn=1_000, need=3_000)})
    assert why(move("B01", 2_999, **FAILING), desk=desk) == ["below_what_it_recently_needed"]
    assert why(move("B01", 3_000, **FAILING), desk=desk) == []


def test_a_cut_that_will_be_refused_pays_for_nothing():
    up = move("B01", 5_000, proof="proven", needed=5_000)
    moves = fund(FULL, [move("B03", 1_000), up], {"B02": 1_650})
    allowed, refused = check_limits(FULL, moves)
    assert [m.borrower for m, _ in refused] == ["B03"] and {m.borrower: m.limit for m in allowed} == {"B01": 5_000, "B02": 3_000}


def test_security_is_only_for_one_already_lost_whom_nobody_lives_on():
    ask = [Security(n, "late", ("desk",)) for n in ("B01", "B02", "B03")]
    allowed, refused = check_security(DESK.borrowers, ask, lost={"B01", "B02"}, needed={"B02"})
    assert [m.borrower for m in allowed] == ["B01"] and [w for _, w in refused] == ["others_depend_on_it", "not_judged_lost"]


def test_a_cover_is_made_as_large_as_the_funds_allow_and_a_lot_is_not():
    desk = Desk(5_000, {"B01": Borrower(2_000, 1_900), "B02": Borrower(3_000, 1_000)}, cap=5_000)
    cover = move("B01", 2_500, proof="cover", needed=2_500)
    assert {m.borrower: m.limit for m in fund(desk, [cover], {"B02": 2_800})} == {"B01": 2_200, "B02": 2_800}
    assert [m.borrower for m in fund(desk, [move("B01", 2_500, proof="proven", needed=2_500)], {"B02": 2_800})] == ["B01"]


def test_room_for_a_far_season_is_lent_last_and_only_in_part():
    desk = Desk(6_000, {"B01": Borrower(2_000, 2_000), "B02": Borrower(2_000, 500), "B03": Borrower(2_000, 500)}, cap=5_000)
    lent = lambda up: {m.borrower: m.limit for m in fund(desk, [move("B01", up, proof="cover", needed=up)], {"B02": 1_800, "B03": 2_000}, later={"B03": 1_000})}
    assert lent(2_200) == {"B01": 2_200, "B02": 1_800}
    assert lent(2_500) == {"B01": 2_500, "B02": 1_800, "B03": 1_700}
    assert lent(4_000) == {"B01": 3_200, "B02": 1_800, "B03": 1_000}
