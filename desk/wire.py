"""Everything Sim Hours sends and everything we send back, with the time, in .local/events.jsonl.

Tokens, secrets and keys are blanked before a line is written. Nothing is written until `start` names the
file, so tests and imports leave no trace.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_path: Path | None = None
SECRET_NAME = re.compile(r"token|secret|authorization|password|(^|_)key$", re.IGNORECASE)
SECRET_TEXT = re.compile(r"\b(swrelay|swan|whsec|sk-or)[._-][A-Za-z0-9._\-=+/]{16,}")
COUNTS = ("prompt_tokens", "completion_tokens", "max_tokens")  # named like a token, and not one


def start(path: Path) -> None:
    global _path
    path.parent.mkdir(parents=True, exist_ok=True)
    os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    _path = path


def clean(value: Any, name: str = "") -> Any:
    if name not in COUNTS and SECRET_NAME.search(name) and value not in (None, ""):
        return "<hidden>" if not isinstance(value, dict) else {k: "<hidden>" for k in value}
    if isinstance(value, dict):
        return {k: clean(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return SECRET_TEXT.sub("<hidden>", value) if isinstance(value, str) else value


def log(kind: str, **fields: Any) -> None:
    """One line. A log that cannot be written never stops the desk."""
    if _path is None:
        return
    try:
        line = json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "kind": kind, **clean(fields)}, default=str)
        with open(_path, "a", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.write(line + "\n")
    except (OSError, ValueError, TypeError):
        pass
