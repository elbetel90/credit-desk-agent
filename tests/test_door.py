import httpx
import pytest

from desk.door.relay import FrontDoor
from desk.door.store import Store


class Relay:
    def __init__(self):
        self.replies = []

    def call(self, tool, args, timeout=30):
        if tool == "endpoint_reply":
            self.replies.append(args)
        return {"status": "accepted"}


@pytest.fixture
def door(tmp_path):
    return FrontDoor(Relay(), Store(tmp_path / "door.sqlite"))


def send(door, message_id, tool, args=None, run_id="run-1"):
    door.handle({"kind": "call", "message_id": message_id, "tool": tool, "args": args or {}, "run_id": run_id})
    return door.client.replies[-1]


def open_run(door, run_id="run-1"):
    send(door, f"start-{run_id}", "start_session", {"world": {"mcp_url": "https://example.test/mcp"}}, run_id)


def test_describe_names_the_contract(door):
    assert send(door, "m1", "describe")["output"]["contract"] == "operator"


def test_a_tick_delivered_twice_is_recorded_once(door):
    open_run(door)
    tick = {"event_id": "week-1", "kind": "tick"}
    first = send(door, "m1", "deliver", tick)
    again = send(door, "m2", "deliver", tick)  # a new message about the same event
    assert first["output"] == again["output"]
    work = door.store.next_tick()
    door.store.done(work["seq"])
    assert door.store.next_tick() is None


def test_an_unworked_tick_survives_a_restart(door):
    open_run(door)
    send(door, "m1", "deliver", {"event_id": "week-1", "kind": "tick"})
    assert Store(door.store.path).next_tick()["event_id"] == "week-1"


def test_stop_ends_the_work_and_a_new_session_call_does_not_undo_it(door):
    open_run(door)
    send(door, "m1", "deliver", {"event_id": "week-1", "kind": "tick"})
    send(door, "m2", "stop", {"stop_id": "s1"})
    open_run(door)  # the same run again
    assert door.store.next_tick() is None
    assert send(door, "m3", "status")["output"] == {"state": "stopped"}


def test_an_unknown_tool_is_refused(door):
    assert send(door, "m1", "set_limit")["error"] == {"code": "unknown_tool"}


def test_the_token_file_is_private(door):
    assert door.store.path.stat().st_mode & 0o077 == 0


def test_a_tick_is_stored_before_a_broken_line_is_waited_for(tmp_path):
    from desk.door.relay import FrontDoor
    from desk.door.store import Store
    from desk.door.tools import start_session
    from desk.mcp import McpError

    store, stored = Store(tmp_path / "d.sqlite"), []
    with store.transaction() as db:
        start_session(db, {"run_id": "r1", "world": {}})

    class Broken:
        def call(self, *_):
            stored.append(bool(store.next_tick()))
            raise McpError("line is down")

    FrontDoor(Broken(), store, retry_s=0).handle({"message_id": "m1", "run_id": "r1", "kind": "call", "tool": "deliver", "args": {"event_id": "e1", "kind": "tick"}})
    assert stored and all(stored)
