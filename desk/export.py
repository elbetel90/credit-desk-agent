"""python -m desk.export RUN_FOLDER NAME [--link URL] [--score N]: write runs/NAME/ for the repository.

Only what our desk judged and did is written. The desk's pages, files and statements are its books,
which may not be shared, so none of them is copied.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

from .actor import OUTLOOK, VISIT
from .memory import Memory

ROOT = Path(__file__).resolve().parents[1]


def decisions(memory: Memory) -> list[dict[str, Any]]:
    """One row for each week, tool and borrower: the last word on it."""
    rows: dict[tuple[int, str, str], dict[str, Any]] = {}
    for r in memory.journal():
        kind, _, tool = r["tool"].partition(":")
        if kind == "warning":
            rows[r["week"], kind, r["args"]["borrower"]] = {
                "week": r["week"], "tool": kind, "borrower": r["args"]["borrower"], "outcome": "raised", "why": r["body"]}
        if kind == "decision":
            rows[r["week"], tool, r["args"]["borrower"]] = {"week": r["week"], "tool": tool, **r["body"]}
        elif kind == "corrected":
            rows[r["week"], r["tool"], r["args"]["borrower"]] = {
                "week": r["week"], "tool": tool, "borrower": r["args"]["borrower"], "outcome": "corrected", "why": r["body"]}
        elif kind == "refused":
            rows[r["week"], r["tool"], r["args"]["move"]] = {
                "week": r["week"], "tool": tool, "move": r["args"]["move"], "outcome": "refused", "why": r["body"]}
    # Visits and outlooks have no decision entry: take what we sent, never what the desk answered.
    with closing(memory.open()) as db:
        sent = db.execute("SELECT week, tool, borrower, args, state FROM writes WHERE tool IN (?, ?)", (VISIT, OUTLOOK)).fetchall()
    for r in sent:
        what = {"borrower": r["borrower"]} if r["tool"] == VISIT else {"filed": json.loads(r["args"])}
        rows[r["week"], r["tool"], r["borrower"]] = {"week": r["week"], "tool": r["tool"], **what, "outcome": r["state"]}
    return sorted(rows.values(), key=lambda row: (row["week"], row["tool"]))


def judgements(memory: Memory) -> list[dict[str, Any]]:
    with closing(memory.open()) as db:
        rows = db.execute("SELECT borrower, week, body FROM records ORDER BY week, borrower").fetchall()
    return [{"week": r["week"], "borrower": r["borrower"], **json.loads(r["body"])} for r in rows]


def line(row: dict[str, Any]) -> str:
    what = row.get("borrower") or row.get("move") or json.dumps(row.get("filed"))
    if "limit" in row:
        what = f"{what} to {row['limit']}"
    why = row.get("why") or row.get("reason") or ""
    evidence = "; ".join(row.get("evidence") or [])
    return f"- {row['tool']} {what}: **{row['outcome']}**. {why}" + (f" Evidence: {evidence}" if evidence else "")


def export(memory: Memory, out: Path, version: str, link: str = "", score: str = "") -> None:
    out.mkdir(parents=True, exist_ok=True)
    done, judged = decisions(memory), judgements(memory)
    lines = [f"# Run {out.name}", "", f"- Link: {link or 'not recorded'}", f"- Version: {version}", f"- Score: {score or 'not recorded'}"]
    for week in sorted({r["week"] for r in done + judged}):
        lines += ["", f"## Week {week}", ""]
        lines += [line(r) for r in done if r["week"] == week] or ["- no move"]
        lines += [f"- {j['borrower']}: {j.get('chance_of_stopping')}% chance of stopping. {j.get('verdict', '')}"
                  for j in judged if j["week"] == week]
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    (out / "decisions.json").write_text(json.dumps(done, indent=2) + "\n")
    (out / "judgements.json").write_text(json.dumps(judged, indent=2) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(prog="desk.export", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path, help="a folder under .local/runs/")
    parser.add_argument("name")
    parser.add_argument("--link", default="")
    parser.add_argument("--score", default="")
    args = parser.parse_args()
    if not (args.run / "run.sqlite").is_file():
        raise SystemExit(f"no run at {args.run}")
    version = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    export(Memory(args.run / "run.sqlite"), ROOT / "runs" / args.name, version or "unknown", args.link, args.score)
    print(f"written to runs/{args.name}/; read it before committing it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
