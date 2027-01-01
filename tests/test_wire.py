import json
import time

from desk import wire
from desk.door.relay import FrontDoor, time_left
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


def test_a_reply_is_never_held_past_the_deadline():
    assert time_left({}) == 0 and time_left({"deadline_ms": 3_000}) == 0
    assert time_left({"deadline_ms": 60_000}) == 51 and time_left({"deadline_ms": 10_000_000}) == 100
    assert 40 < time_left({"deadline_ms": int((time.time() + 60) * 1000)}) <= 51


class Relay:
    def __init__(self):
        self.called = []

    def call(self, tool, args, timeout=30):
        self.called.append(tool)
        return {"status": "accepted"}


def test_a_tick_is_answered_after_its_work_on_the_reply_connection(tmp_path):
    store, poll, replies = Store(tmp_path / "door.sqlite"), Relay(), Relay()
    door = FrontDoor(poll, store, replies=replies)
    item = {"message_id": "m1", "kind": "call", "tool": "deliver", "run_id": "r1", "deadline_ms": 20_000,
            "args": {"event_id": "e1", "kind": "tick"}}
    worked = []
    real = store.worked

    def work_then_answer(run, event):
        worked.append(1)
        if len(worked) == 1:
            return False
        with store.transaction() as db:
            db.execute("UPDATE events SET done = 1 WHERE session = ? AND id = ?", (run, event))
        return real(run, event)

    store.worked = work_then_answer
    door.handle(item)
    assert len(worked) == 2 and replies.called == ["endpoint_inbox_ack", "endpoint_reply"] and not poll.called
