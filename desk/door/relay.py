"""Connect out to the Sim Hours relay and answer what it sends.

Adapted from our Week 3 operator agent: one warm connection, the first answer kept, and an answer
stored by message id so that handling an item again changes nothing.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .. import wire
from ..mcp import McpClient as RelayClient
from ..mcp import McpError as RelayError
from ..mcp import Refused
from .store import Store, answer_for, save_answer
from .tools import TOOLS

logger = logging.getLogger("desk.relay")
WAIT_S = 20
MAX_OUTPUT_BYTES = 64 * 1024
MOST_HELD_S = 100.0  # a week on the desk is about two minutes


def time_left(item: dict[str, Any]) -> float:
    """How long a reply may be held, from the deadline the relay names, with a margin. Without one: not at all."""
    given = item.get("deadline_ms")
    if not isinstance(given, (int, float)):
        return 0.0
    seconds = given / 1000 - time.time() if given > 1e11 else given / 1000  # a moment, or a length
    return max(0.0, min(seconds - max(5.0, seconds * 0.15), MOST_HELD_S))


class FrontDoor:
    def __init__(self, client: RelayClient, store: Store, retry_s: float = 1.0, replies: RelayClient | None = None):
        # replies and acks have their own connection, so that they never queue behind the long poll
        self.client, self.replies, self.store, self.retry_s = client, replies or client, store, retry_s
        self.stopping = threading.Event()

    def answer(self, item: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
        """The output for one item, or an error code. The same message id gets the same answer."""
        kind, message_id = item.get("kind"), item["message_id"]
        if kind == "health":
            name = item.get("tool") or "describe"
        elif kind == "call":
            name = item.get("tool")
        elif kind == "webhook":
            name = "deliver"  # a world event sent as a webhook is an event like any other
        else:
            return None, "unsupported_kind"
        if name not in TOOLS:
            return None, "unknown_tool"
        args = dict(item.get("args") or {})
        if kind == "webhook":
            args = {"event_id": item.get("webhook_id") or message_id, "kind": item.get("type"), "payload": item.get("body")}
        if item.get("run_id"):
            args.setdefault("run_id", item["run_id"])
        with self.store.transaction() as db:
            output = answer_for(db, message_id)
            if output is None:
                output = TOOLS[name](db, args)
                if len(json.dumps(output).encode()) > MAX_OUTPUT_BYTES:
                    raise ValueError("answer too large")
                save_answer(db, message_id, output)
        return ({} if kind == "webhook" else output), None

    def handle(self, item: dict[str, Any]) -> None:
        message_id = item.get("message_id")
        if not message_id:
            logger.error("item without a message_id")
            return
        wire.log("relay_item", item=item)
        try:
            self.replies.call("endpoint_inbox_ack", {"message_id": message_id})
        except RelayError as e:
            logger.warning("ack of %s failed (%s); handling it anyway", message_id, e)
        try:
            output, error = self.answer(item)
        except Exception as e:
            logger.error("item %s failed: %s", message_id, type(e).__name__)
            output, error = None, "failed"
        if not error and item.get("kind") == "call" and item.get("tool") == "deliver":
            self.hold(item)
        reply = {"message_id": message_id, **({"error": {"code": error}} if error else {"output": output})}
        outcome = "not_sent"
        for attempt in range(3):  # the first reply wins, so sending it again is safe
            try:
                outcome = self.replies.call("endpoint_reply", reply).get("status", "unknown")
                break
            except RelayError as e:
                logger.warning("reply to %s failed: %s", message_id, e)
                time.sleep(self.retry_s * attempt)
        wire.log("relay_reply", reply=reply, outcome=outcome)
        logger.info("%s %s %s -> %s", item.get("kind"), item.get("tool", ""), message_id, error or outcome)

    def hold(self, item: dict[str, Any]) -> None:
        """A tick is answered when its work is done, so that the desk is looked at after we acted. Never past the deadline."""
        args = item.get("args") or {}
        run, event = args.get("run_id") or item.get("run_id"), args.get("event_id")
        began, most = time.monotonic(), time_left(item)
        done = False
        while not self.stopping.is_set() and time.monotonic() - began < most:
            done = self.store.worked(run, event)
            if done:
                break
            self.stopping.wait(0.5)
        wire.log("reply_held", event_id=event, seconds=round(time.monotonic() - began, 1), allowed=round(most, 1), work_done=done)

    def run(self) -> None:
        """Poll until told to stop. A refused key ends the process; anything else is retried."""
        pause = self.retry_s
        with ThreadPoolExecutor(max_workers=4) as pool:
            while not self.stopping.is_set():
                try:
                    item = self.client.call("endpoint_inbox_next", {"wait_s": WAIT_S}, WAIT_S + 15).get("item")
                except Refused:
                    raise
                except RelayError as e:
                    logger.warning("poll failed: %s", e)
                    self.stopping.wait(pause)
                    pause = min(pause * 2, 30)
                    continue
                pause = self.retry_s
                if item:
                    pool.submit(self.handle, item)
