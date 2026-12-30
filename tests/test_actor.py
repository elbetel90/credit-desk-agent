import pytest
from fake_desk import FakeDesk

from desk.actor import Actor
from desk.memory import Memory


class Crash(Exception):
    pass


@pytest.fixture
def parts(tmp_path):
    desk, memory, stop = FakeDesk(), Memory(tmp_path / "run.sqlite"), []
    make = lambda: Actor(desk, memory, lambda: bool(stop), desk.limits.get)
    return desk, memory, stop, make


def sent(desk, tool):
    return [c for c in desk.calls if c[0] == tool]


def raise_limit(actor, limit=1100):
    return actor.write(1, "credit_set_limit", {"borrower": "B01", "limit": limit, "reason": "r"}, "B01")


def test_the_same_week_worked_twice_writes_once(parts):
    desk, _, _, make = parts
    assert raise_limit(make()) == raise_limit(make()) == "done"
    assert len(sent(desk, "credit_set_limit")) == 1


def die_after(desk):
    """The desk does the work, and the program ends before it hears so."""
    real = desk.ask

    def ask(tool, arguments, timeout=30):
        real(tool, arguments)
        desk.ask = real
        raise Crash()
    desk.ask = ask


def test_after_a_crash_a_limit_that_arrived_is_not_sent_again(parts):
    desk, _, _, make = parts
    die_after(desk)
    with pytest.raises(Crash):
        raise_limit(make())
    assert raise_limit(make()) == "done" and len(sent(desk, "credit_set_limit")) == 1


def test_after_a_lost_call_a_limit_that_did_not_arrive_is_sent_again(parts):
    desk, _, _, make = parts
    desk.fail = {"credit_set_limit": 1}
    assert raise_limit(make()) == "unsure"
    assert raise_limit(make()) == "done" and desk.limits["B01"] == 1100


def test_a_visit_that_may_have_happened_is_not_repeated(parts):
    desk, _, _, make = parts
    desk.fail = {"credit_send_officer": 1}
    visit = lambda: make().write(1, "credit_send_officer", {"borrower": "B01"}, "B01")
    assert visit() == "unsure" and visit() == "unsure"
    assert len(sent(desk, "credit_send_officer")) == 1


def test_nothing_is_written_after_a_stop(parts):
    desk, _, stop, make = parts
    stop.append(True)
    assert raise_limit(make()) == "stopped" and not desk.calls


def test_no_other_tool_can_be_written(parts):
    with pytest.raises(ValueError):
        parts[3]().write(1, "credit_open_desk", {})


def test_a_refused_move_is_kept_with_its_reason(parts):
    _, memory, _, make = parts
    make().refusal(1, "credit_set_limit", "B01 to 9000", "over_funds")
    assert memory.journal(1)[0]["body"] == "over_funds"
