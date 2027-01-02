from fake_desk import FakeDesk

from desk.door.store import Store
from desk.door.tools import deliver, start_session, stop
from desk.mcp import unwrap
from desk.memory import Memory
from desk.worker import TRIES, NoModel, Worker, connect_desk, folder, week_of


def setup(tmp_path, desk):
    store = Store(tmp_path / "door.sqlite")
    with store.transaction() as db:
        start_session(db, {"run_id": "r1", "world": {"mcp_url": "https://example.test/mcp"}})
        deliver(db, {"run_id": "r1", "event_id": "e1", "kind": "tick"})
    return store, Worker(store, NoModel(), tmp_path, lambda world: desk, wait_s=0)


def test_a_tick_is_worked_once_and_the_week_saved(tmp_path):
    store, worker = setup(tmp_path, FakeDesk())
    assert worker.step() and not worker.step()
    saved = Memory(folder(tmp_path, "r1") / "run.sqlite").journal(1)
    assert any(r["tool"] == "credit_read_statement" for r in saved)


def test_a_desk_that_is_not_ready_is_tried_again(tmp_path):
    desk = FakeDesk()
    desk.fail = {"credit_read_desk": 2}  # one whole attempt
    store, worker = setup(tmp_path, desk)
    worker.step()
    assert store.next_tick()
    worker.step()
    assert not store.next_tick()


def test_a_desk_that_stays_away_is_given_up(tmp_path):
    desk = FakeDesk()
    desk.fail = {"credit_read_desk": 1000}
    store, worker = setup(tmp_path, desk)
    for _ in range(TRIES):
        worker.step()
    assert not store.next_tick()


def test_a_stopped_run_is_not_worked(tmp_path):
    desk = FakeDesk()
    store, worker = setup(tmp_path, desk)
    with store.transaction() as db:
        stop(db, {"run_id": "r1"})
    assert not worker.step() and not desk.calls


def test_the_desk_is_called_with_the_runs_token():
    client = connect_desk({"mcp_url": "https://example.test/mcp", "app_token": "t0ken"})
    assert client._http.headers["Authorization"] == "Bearer t0ken"


def test_the_week_is_the_one_the_tick_names():
    assert week_of({"payload": {"week": 7}}) == 7 and week_of({"payload": {}}) is None


def test_an_error_inside_the_desks_wrapping_is_an_error():
    closed = {"ok": True, "data": {"status": "error", "response": {"error": "desk_not_open"}}, "error": None}
    assert unwrap(closed, False) == ({"error": "desk_not_open"}, True)
    opened = {"ok": True, "data": {"status": "ok", "response": {"ok": True}}, "error": None}
    assert unwrap(opened, False) == ({"ok": True}, False)


def test_a_tick_that_arrives_before_its_session_waits_for_it(tmp_path):
    store = Store(tmp_path / "door.sqlite")
    with store.transaction() as db:
        deliver(db, {"run_id": "r1", "event_id": "e1", "kind": "tick"})
    assert not store.next_tick()
    with store.transaction() as db:
        start_session(db, {"run_id": "r1", "world": {"mcp_url": "https://example.test/mcp"}})
    assert store.next_tick()


def test_the_length_of_a_week_is_read_from_the_runs_own_time():
    from desk.worker import clock

    start = {"virtual_now": "2026-12-28T06:01:00Z", "received_at": 1000.0}
    tick = lambda when, came, note="It closes at the end of the virtual day.": {"virtual_now": when, "received_at": came, "payload": {"note": note}}
    one = tick("2026-12-28T06:10:00Z", 1000.75, "It closes at the end of virtual day 3.")
    two = tick("2026-12-31T06:30:00Z", 1364.0)
    assert 240 < clock([start, one])[1] < 250  # 65.8 hours, 12 minutes a second, and a quarter kept back as it was measured over a second
    assert 86 < clock([start, one, two, tick("2027-01-01T06:30:00Z", 1484.0)])[1] < 89
    half = lambda m: m | {"received_at": 1000 + 2 * (m["received_at"] - 1000)}
    assert 174 < clock([half(m) for m in (start, one, two, tick("2027-01-01T06:30:00Z", 1484.0))])[1] < 176  # a run half as fast
    assert clock([start]) == clock([{}, {}]) == (None, None)
    # One that came 20 seconds late changes neither the length of the week nor when it closes.
    three, late = tick("2027-01-01T06:30:00Z", 1484.0), tick("2027-01-02T06:30:00Z", 1624.0)
    (began, lasts), (on_time, _) = clock([start, one, two, three, late]), clock([start, one, two, three, late | {"received_at": 1604.0}])
    assert 86 < lasts < 89 and abs(began - on_time) < 3
