"""python -m desk.door: connect to the Sim Hours relay and answer it.

The relay key is read from a file only its owner can read, never from the command line:
SIMHOURS_CREDIT_KEY_FILE, by default ~/.config/simhours/credit-desk-relay.key
"""

from __future__ import annotations

import logging
import os
import signal
import stat
import sys
from pathlib import Path

from .. import wire
from ..mcp import McpClient, Refused
from .relay import FrontDoor
from .store import Store

LOCAL = Path(__file__).resolve().parents[2] / ".local"
URL = "https://simhours.10academy.org/api/mcp/relay"


def read_key(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"no relay key at {path}: register the endpoint and save its key there")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise SystemExit(f"others can read {path}: run chmod 600 on it")
    key = path.read_text().strip()
    if not key.startswith("swrelay."):
        raise SystemExit(f"{path} does not hold a relay key (it starts with swrelay.)")
    return key


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    path = os.environ.get("SIMHOURS_CREDIT_KEY_FILE", "~/.config/simhours/credit-desk-relay.key")
    url = os.environ.get("SIMHOURS_RELAY_URL", URL)
    key = read_key(Path(path).expanduser())
    client, replies = McpClient(url, key), McpClient(url, key)
    wire.start(LOCAL / "events.jsonl")
    door = FrontDoor(client, Store(LOCAL / "front-door.sqlite"), replies=replies)
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: door.stopping.set())
    logging.info("connecting to %s", url)
    try:
        door.run()
    except Refused as e:
        logging.error("the relay refused the key (%s)", e)
        return 2
    finally:
        client.close()
        replies.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
