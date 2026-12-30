from fake_desk import FakeDesk

from desk.door.store import Store
from desk.door.tools import deliver, start_session, stop
from desk.memory import Memory
from desk.worker import TRIES, NoModel, Worker, folder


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
