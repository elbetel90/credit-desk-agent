"""A whole quarter against the invented desk, with a scripted model."""

import json

import pytest
from fake_desk import FakeDesk

from desk import gate
from desk.actor import Actor
from desk.llm import Answer, SpendLimit
from desk.memory import Memory
from desk.reader import Reader
from desk.week import Shapes, desk_figures, run_week

SHAPES = Shapes(
    figures=lambda body: gate.Desk(funds=10_000, cap=8_000, borrowers={
        b["id"]: gate.Borrower(limit=b["limit"], drawn=b["limit"] // 2) for b in body["borrowers"]}),
    outlook_args=lambda chances: {"chances": chances})


class Script:
    """Answers by agent. Keeps what each one was shown."""

    def __init__(self, plan, agree=True, **judged):
        self.plan, self.agree, self.judged, self.seen = plan, agree, judged, []

    def complete(self, *, tier, system, prompt):
        agent = "analyst" if system.startswith("You judge") else "allocator" if system.startswith("You divide") else "challenger"
        self.seen.append((agent, prompt))
        said = {"analyst": {"chance_of_stopping": 10, "verdict": "trading", "evidence": ["statement week 1"], **self.judged},
                "allocator": self.plan, "challenger": {"agree": self.agree, "why": "statement week 1"}}[agent]
        return Answer(json.dumps(said), "scripted", 1, 1, 0.0)


def limit(borrower, amount):
    return {"borrower": borrower, "limit": amount, "reason": "steady sales", "evidence": ["statement week 1"]}


@pytest.fixture
def quarter(tmp_path):
    desk, memory = FakeDesk(), Memory(tmp_path / "run.sqlite")

    def run(model, weeks=(1,), shapes=SHAPES):
        for number in weeks:
            actor = Actor(desk, memory, lambda: False, desk.limits.get)
            assert run_week(number, Reader(desk, memory), actor, memory, model, shapes)
        return desk, memory
    return run


def written(desk, tool):
    return [a for t, a in desk.calls if t == tool]


def test_a_quarter_runs_and_files_the_outlook_three_times(quarter):
    desk, _ = quarter(Script({"limits": [limit("B01", 1_050)]}), weeks=range(1, 14))
    assert len(written(desk, "credit_file_outlook")) == 3
    assert len(written(desk, "credit_set_limit")) == 26  # both borrowers, every week
    assert len(written(desk, "credit_open_desk")) == 1


def test_the_tick_after_the_quarter_only_reads_the_desk(quarter):
    model = Script({"limits": [limit("B01", 1_050)]})
    desk, memory = quarter(model, weeks=(14,))
    assert [t for t, _ in desk.calls] == ["credit_open_desk", "credit_read_desk"] and not model.seen
    assert any(r["tool"] == "credit_read_desk" and r["week"] == 14 for r in memory.journal())


def test_an_analyst_sees_one_borrower_only(quarter):
    model = Script({})
    quarter(model)
    first = [p for agent, p in model.seen if agent == "analyst"]
    assert len(first) == 4 and not any("B01" in p and "B02" in p for p in first)


def test_a_week_worked_twice_changes_the_desk_once(quarter):
    model = Script({"limits": [limit("B01", 1_050)], "visits": ["B01", "B02"]})
    desk, _ = quarter(model, weeks=(1, 1))
    assert len(written(desk, "credit_set_limit")) == 2 and len(written(desk, "credit_send_officer")) == 2


def test_the_challenger_can_stop_a_large_increase(quarter):
    desk, memory = quarter(Script({"limits": [limit("B01", 1_200)]}, agree=False, proof="early", proof_record="statement: new receipts"))
    assert desk.limits["B01"] == 1000
    assert any(r["body"].startswith("challenger") for r in memory.journal() if r["tool"].startswith("refused"))


def test_a_raise_that_adds_nothing_to_the_book_is_not_made_whoever_agrees(quarter):
    desk, memory = quarter(Script({"limits": [limit("B01", 9_000)]}))
    assert desk.limits["B01"] == 1000
    assert any(r["tool"] == "corrected:credit_set_limit" for r in memory.journal())


@pytest.mark.parametrize("record, limited", [("file: it says orders are waiting", 1000), ("statement: a deposit came in", 1545)])
def test_what_a_borrower_says_of_itself_is_no_proof(quarter, record, limited):
    desk, _ = quarter(Script({"limits": [limit("B01", 9_000)]}, proof="proven", proof_record=record, has_to_draw=1_000))
    assert desk.limits["B01"] == limited


def test_the_allocator_sees_requests_and_visits(quarter):
    model = Script({})
    quarter(model)
    shown = next(p for agent, p in model.seen if agent == "allocator")
    assert "credit_read_file" in shown and "credit_send_officer" in shown


def test_without_a_model_budget_every_limit_is_held(quarter):
    class Broke:
        def complete(self, **_):
            raise SpendLimit("0 used of 0")

    desk, memory = quarter(Broke(), weeks=(1, 2))
    assert desk.limits == {"B01": 1000, "B02": 2000} and len(written(desk, "credit_set_limit")) == 4
    assert len(written(desk, "credit_file_outlook")) == 1  # the forecast has its own chances
    assert any(r["tool"] == "credit_read_statement" for r in memory.journal())


def test_while_the_figures_cannot_be_read_no_limit_is_changed(quarter):
    desk, _ = quarter(Script({"limits": [limit("B01", 1_050)], "visits": ["B01"]}), shapes=Shapes())
    assert not written(desk, "credit_set_limit") and len(written(desk, "credit_send_officer")) == 2


def test_each_agent_asks_the_model_set_for_it():
    from desk import agents
    from desk.llm import settings

    class Note(Script):
        def complete(self, **call):
            self.tier = call["tier"]
            return super().complete(**call)

    model = Note({})
    agents.analyse(model, "B01", None, "s", None, None, None, "")
    assert model.tier == "analyst"
    agents.challenge(model, "B01", 1, 2, None, "s", None)
    assert model.tier == "deep"  # there is time for the stronger one
    assert {*agents.TIERS.values(), agents.DEEP} <= set(settings()["tiers"])


def page(**over):
    line = {"id": "B01", "limit": 1000, "drawn": 900, "group": "", "status": "trading", "security": "none"}
    return {"funds": 5000, "one_borrower_or_group_limit": 2000, "borrowers": [line | over]}


def test_the_desk_page_is_read_and_a_gap_in_it_moves_nothing():
    desk = desk_figures(page(group="Family", status="stopped trading"))
    assert (desk.funds, desk.cap, desk.borrowers["B01"].group, desk.borrowers["B01"].stopped) == (5000, 2000, "Family", True)
    assert desk_figures(page(drawn=None)) is None and desk_figures({"borrowers": []}) is None


def test_the_outlook_is_filed_in_the_desks_shape():
    assert Shapes().outlook_args({"B01": 10}) == {"chances": {"B01": 10}}


def test_the_officer_sees_the_unseen_first_and_not_the_same_thing_thrice():
    from desk.week import _to_visit

    class Seen:
        def __init__(self, reports):
            self.said = reports

        def reports(self, week):
            return self.said

    judged = {n: {"chance_of_stopping": c} for n, c in (("B01", 10), ("B02", 90), ("B03", 50), ("B04", 70))}
    seen = {"B02": [(2, "shut")], "B03": [(1, "busy"), (2, "busy")]}
    assert _to_visit(3, judged, Seen(seen)) == ["B04", "B01"]
    assert _to_visit(6, judged, Seen(seen)) == ["B04", "B01", "B02"]
    assert _to_visit(3, judged, Seen(seen), {"B01"}) == ["B01", "B04"]  # a visit can decide its request
    assert _to_visit(3, judged, Seen(seen), {"B04"}, {"B01"}) == ["B01", "B04"]  # the papers of a payer that broke off come before a request


def test_a_week_worked_again_sends_no_third_visit(quarter):
    desk, _ = quarter(Script({}), weeks=(1, 1, 1))
    assert len(written(desk, "credit_send_officer")) == 2


def test_a_proven_raise_the_allocator_left_out_is_still_put_to_the_challenger(quarter):
    told = {"proof": "proven", "proof_record": "visit: a deposit slip", "has_to_draw": 1_000}
    desk, _ = quarter(Script({"limits": [limit("B01", 1_000)]}, **told))
    assert desk.limits["B01"] == 1545  # what it draws, the whole lot, and a little more


def test_the_challenger_can_refuse_a_raise_the_code_put_forward(quarter):
    told = {"proof": "proven", "proof_record": "visit: a deposit slip", "has_to_draw": 1_000}
    desk, _ = quarter(Script({"limits": [limit("B01", 1_000)]}, agree=False, **told))
    assert desk.limits["B01"] == 1000


COVER = {"proof": "cover", "proof_record": "computed: the payer came back last year", "has_to_draw": 800, "cause": "timing", "chance_of_stopping": 75}


def test_nothing_is_covered_when_something_broke(quarter):
    desk, _ = quarter(Script({"limits": [limit("B01", 1_000)]}, **{**COVER, "cause": "lasting"}))
    assert desk.limits["B01"] <= 1000


def test_security_waits_for_a_second_week_that_says_lost(quarter):
    lost = Script({"limits": [], "security": [limit("B01", 0)]}, cause="lasting", chance_of_stopping=90)
    desk, _ = quarter(lost, weeks=(1,))
    assert not written(desk, "credit_ask_security")
    desk, memory = quarter(lost, weeks=(2,))
    why = [r["body"] for r in memory.journal() if r["tool"] == "refused:credit_ask_security"]
    # Then only the question whether it helps is left. This desk's statements cannot be read, so nothing shows that it does.
    assert why == ["not_judged_lost", "no_better_than_doing_nothing"] and not written(desk, "credit_ask_security")


def test_what_we_did_is_shown_with_what_followed(tmp_path):
    from desk.reader import Week
    from desk.week import _what_we_did
    memory = Memory(tmp_path / "run.sqlite")
    memory.note(1, "credit_read_desk", {}, {"borrowers": [{"id": "B01", "limit": 900}]})
    memory.note(1, "credit_set_limit", {"borrower": "B01", "limit": 900}, {})
    memory.note(2, "credit_set_limit", {"borrower": "B01", "limit": 700}, {})
    week = Week(4, statements={"B01": [f"{w}|in|Buyer|{100 if w < 2 else 60}" for w in range(-7, 4)]})
    assert _what_we_did("B01", week, memory) == ["week 2: limit 900 to 700; receipts 100 a week before, 60 since"]


@pytest.mark.parametrize("broke, failing", [("", False), ("statement: receipts fell", False), ("visit: the work went to another firm", True)])
def test_a_late_payer_that_pays_others_is_not_a_failure_until_a_record_shows_a_break(tmp_path, broke, failing):
    from desk.facts import LATE
    from desk.reader import Week
    from desk.week import _confirm
    memory = Memory(tmp_path / "run.sqlite")
    actor = Actor(FakeDesk(), memory, lambda: False, lambda n: None)
    actor.write(1, "credit_send_officer", {"borrower": "B01"}, "B01")
    said = {"B01": {"chance_of_stopping": 85, "cause": "lasting", "what_broke": broke}}
    _confirm(Week(2, statements={"B01": []}), said, memory, actor, gate.Policy(), {"B01": {LATE: ["x"]}})
    assert said["B01"]["failing"] is failing


@pytest.mark.parametrize("cause, proof", [("timing", "cover"), ("lasting", "none"), ("unclear", "none")])
def test_a_late_payer_counts_as_a_reason_to_cover_only_when_nothing_broke(tmp_path, cause, proof):
    from desk.facts import LATE
    from desk.reader import Week
    from desk.week import _with_proof
    actor = Actor(FakeDesk(), Memory(tmp_path / "run.sqlite"), lambda: False, lambda n: None)
    found = _with_proof(Week(2), None, {"B01": {"cause": cause, "proof": "none"}}, actor, {"B01": {LATE: ["still pays others"]}})
    assert found["B01"]["proof"] == proof


@pytest.mark.parametrize("record, proof", [("computed: it still pays others a little", "none"), ("visit: its bank confirmed the payment", "cover")])
def test_a_weak_payer_alone_is_no_reason_to_cover(tmp_path, record, proof):
    from desk.facts import WEAK
    from desk.reader import Week
    from desk.week import _with_proof
    actor = Actor(FakeDesk(), Memory(tmp_path / "run.sqlite"), lambda: False, lambda n: None)
    actor.write(1, "credit_send_officer", {"borrower": "B01"}, "B01")
    found = _with_proof(Week(2), None, {"B01": {"cause": "timing", "proof": "cover", "proof_record": record}}, actor, {"B01": {WEAK: ["x"]}})
    assert found["B01"]["proof"] == proof


@pytest.mark.parametrize("item, fine", [("prior judgement (week 2): 60%", True), ("what the bank did: week 5 limit cut", True), ("a feeling", False)])
def test_evidence_may_name_our_last_view_beside_a_record(item, fine):
    from desk.agents import cites_read
    assert cites_read(["statement: week 3", item], {"statement", "computed"}) is fine
    assert not cites_read(["prior judgement (week 2): 60%"], {"statement"})


def test_the_allocator_alone_takes_no_room_that_the_plan_leaves(quarter):
    desk, memory = quarter(Script({"limits": [limit("B01", 600)]}, cause="lasting", chance_of_stopping=90))
    assert desk.limits["B01"] == 1000
    assert any("a cut that the plan does not make" in str(r["body"]) for r in memory.journal() if r["tool"].startswith("corrected"))


def test_the_funds_of_a_raise_that_was_turned_down_go_to_the_next_best_use():
    from test_plan import exporter, firm, planner
    plan = planner(9_000, B01=exporter(), B02=firm(drawn=5_000, limit=5_200, opening=5_200))
    plan.refused.add("B01")
    assert plan.best().limits["B01"] == 1_300  # no second try for the one that was turned down


def test_a_model_that_is_too_slow_does_not_hold_up_the_week(monkeypatch):
    import time

    from desk import agents

    class Slow:
        def complete(self, **_):
            time.sleep(3)

    monkeypatch.setattr(agents, "ANSWER_BY", {"allocator": 0.022})
    monkeypatch.setattr(agents, "_week", [time.monotonic(), 100.0])
    began = time.monotonic()
    assert agents.ask(Slow(), "allocator", "", lambda a: True) is None and time.monotonic() - began < 2.8


def test_a_raise_is_made_as_far_as_the_desk_says_it_is_free(quarter, monkeypatch):
    from desk import week as weeks

    sent = []
    monkeypatch.setattr(weeks.gate, "trim_groups", lambda desk, allowed: [weeks.gate.Limit("B01", 1_500, "x", ("desk: y",))])
    real = weeks._write
    monkeypatch.setattr(weeks, "_write", lambda number, tool, move, actor: sent.append(getattr(move, "limit", None)) or real(number, tool, move, actor))
    read = weeks.Reader.read_week

    def less_free(self, number):
        found = read(self, number)
        found.desk["unallocated"] = 200
        return found

    monkeypatch.setattr(weeks.Reader, "read_week", less_free)
    quarter(Script({"limits": []}))
    assert sent == [1_200]


def test_the_stronger_model_is_asked_when_there_is_time_and_the_other_when_it_fails(monkeypatch):
    import time

    from desk import agents
    from desk.llm import Answer, SpendLimit

    class Two:
        asked = []

        def complete(self, *, tier, **_):
            self.asked.append(tier)
            if tier == "deep":
                raise SpendLimit("too dear")
            return Answer("{}", "m", 1, 1, 0.0)

    for lasts, asked in ((300.0, ["deep", "judge"]), (60.0, ["judge"])):
        Two.asked = []
        monkeypatch.setattr(agents, "_week", [time.monotonic(), lasts])
        assert agents.ask(Two(), "allocator", "", lambda a: True) == {} and Two.asked == asked
