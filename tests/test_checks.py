from fake_desk import FakeDesk
from test_week import SHAPES, Script, limit

from desk import gate
from desk.actor import Actor
from desk.agents import cites_read
from desk.memory import Memory
from desk.reader import Reader
from desk.week import _warnings, run_week


def test_evidence_must_name_a_record_that_was_read():
    assert cites_read(["Statement, week 3: sales down"], {"statement"})
    assert cites_read(["closed files: a like case"], {"closedfiles"})
    assert not cites_read(["visit: shop shut"], {"statement"})
    assert not cites_read(["everyone knows"], {"statement"})
    assert not cites_read([], {"statement"})


def test_a_move_resting_on_a_visit_never_made_is_refused(tmp_path):
    desk, memory = FakeDesk(), Memory(tmp_path / "run.sqlite")
    move = {**limit("B01", 1_050), "evidence": ["visit: stock is full"]}
    run_week(1, Reader(desk, memory), Actor(desk, memory, lambda: False, desk.limits.get), memory, Script({"limits": [move]}), SHAPES, gate.Policy(visits_per_week=0))
    assert desk.limits["B01"] == 1000
    assert any(r["body"] == "evidence_names_no_record_we_read" for r in memory.journal())


def test_a_jump_in_risk_and_a_reversal_raise_warnings():
    before = {"week": 1, "chance_of_stopping": 10, "would_change_if": "a payer stops"}
    assert not _warnings(before, {"chance_of_stopping": 24}, 2)
    assert _warnings(before, {"chance_of_stopping": 25, "reversal_happened": True}, 2) == [
        "chance of stopping up 15 points", "happened: a payer stops"]
    assert not _warnings(None, {"chance_of_stopping": 90}, 1)
