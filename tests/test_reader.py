import pytest
from fake_desk import FakeDesk

from desk.memory import Memory
from desk.reader import spans, Reader
from desk.replay import Replay


@pytest.fixture
def memory(tmp_path):
    return Memory(tmp_path / "run.sqlite")


def test_a_captured_week_reads_the_same_again(memory, tmp_path):
    live = Reader(FakeDesk(), memory)
    live.open()
    week = live.read_week(1)
    again = Reader(Replay(memory.journal()), Memory(tmp_path / "replay.sqlite")).read_week(1)
    assert again == week and not week.missing
    assert set(week.statements) == {"B01", "B02"}


def test_the_desks_own_argument_names_are_used(memory):
    desk = FakeDesk()
    Reader(desk, memory).read_week(1)
    assert ("credit_read_statement", {"borrower_id": "B01"}) in desk.calls


def test_one_failed_read_is_tried_again(memory):
    desk = FakeDesk()
    desk.fail = {"credit_read_desk": 1}
    assert Reader(desk, memory).read_week(1).missing == []


def test_what_cannot_be_read_is_named_not_left_empty(memory):
    desk = FakeDesk()
    desk.fail = {"credit_read_statement": 2}
    week = Reader(desk, memory).read_week(1)
    assert week.missing == ["statement B01"] and "B01" not in week.statements


def test_the_desk_is_opened_once(memory):
    desk = FakeDesk()
    Reader(desk, memory).open()
    Reader(desk, memory).open()  # after a restart
    assert [c[0] for c in desk.calls] == ["credit_open_desk"]


def test_the_latest_record_of_a_borrower_is_kept(memory):
    memory.keep("B01", 1, {"chance": 10})
    memory.keep("B01", 2, {"chance": 30})
    assert memory.record("B01") == {"week": 2, "chance": 30}
    assert memory.record("B02") is None


def test_a_statement_is_asked_for_up_to_this_week(tmp_path):
    class Weeks(FakeDesk):
        def tools(self):
            return [{"name": "credit_read_statement", "inputSchema": {"required": ["borrower", "from_week", "to_week"]}}]

    desk = Weeks()
    Reader(desk, Memory(tmp_path / "run.sqlite")).read_week(3)
    assert [(a["from_week"], a["to_week"]) for t, a in desk.calls if t == "credit_read_statement" and a["borrower"] == "B01"] == [(-7, 0), (1, 3)]


def test_no_statement_read_is_longer_than_eight_weeks():
    assert [(s["from_week"], s["to_week"]) for s in spans(13)] == [(-7, 0), (1, 8), (9, 13)]
