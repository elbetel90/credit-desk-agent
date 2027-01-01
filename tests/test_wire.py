import json

from desk import wire
from desk.door.relay import FrontDoor
from desk.door.store import Store


def test_the_log_holds_no_token_or_key(tmp_path):
    wire.start(tmp_path / "events.jsonl")
    try:
        wire.log("relay_item", item={"args": {"world": {"app_token": "abc", "inbound_secret": "s"}}, "note": "swan.v1." + "x" * 30},
                 headers={"Authorization": "Bearer z"}, prompt_tokens=7)
    finally:
        wire._path = None
    line = json.loads((tmp_path / "events.jsonl").read_text())
    assert "abc" not in str(line) and "xxxx" not in str(line) and "Bearer" not in str(line)
    assert line["prompt_tokens"] == 7 and line["at"]


class Relay:
    def __init__(self):
        self.called = []

    def call(self, tool, args, timeout=30):
        self.called.append(tool)
        return {"status": "accepted"}


def test_a_tick_is_answered_at_once_and_its_work_is_left_to_the_worker(tmp_path):
    store, poll, replies = Store(tmp_path / "door.sqlite"), Relay(), Relay()
    door = FrontDoor(poll, store, replies=replies)
    tick = {"message_id": "m1", "kind": "call", "tool": "deliver", "run_id": "r1", "deadline_ms": 120_000, "args": {"event_id": "e1", "kind": "tick"}}
    door.handle(tick)  # before start_session: kept, and worked once the run has opened
    assert replies.called == ["endpoint_inbox_ack", "endpoint_reply"] and not poll.called
    assert store.next_tick() is None
    door.handle({"message_id": "m2", "kind": "call", "tool": "start_session", "run_id": "r1", "args": {"world": {}}})
    assert store.next_tick()["event_id"] == "e1"
