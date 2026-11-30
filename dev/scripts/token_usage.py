"""Token usage of this Claude Code session, read from its transcript (.jsonl).

Each assistant message in the transcript carries the API `usage` block. This sums it, either for the whole
session or from a start time (e.g. when a drawing was handed over), so a drawing's cost can be reported.

Usage:
  .venv\\Scripts\\python.exe tools\\token_usage.py                       # whole session, newest transcript
  .venv\\Scripts\\python.exe tools\\token_usage.py --since 2026-11-23T22:00  # from a local time
  .venv\\Scripts\\python.exe tools\\token_usage.py --by-turn               # one line per user message
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

PROJECT_DIR = Path.home() / ".claude" / "projects" / "c--RYAN-SE-MCP"
FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def newest_transcript() -> Path:
    return max(PROJECT_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)


def parse_time(s: str) -> dt.datetime:
    """Transcript timestamps are UTC ISO strings ('...Z')."""
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def records(path: Path):
    seen: set[str] = set()
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            yield rec, seen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path, default=None)
    ap.add_argument("--since", help="local time, e.g. 2026-11-23T22:00")
    ap.add_argument("--by-turn", action="store_true")
    a = ap.parse_args()
    path = a.file or newest_transcript()
    since = dt.datetime.fromisoformat(a.since).astimezone() if a.since else None

    total = dict.fromkeys(FIELDS, 0)
    turns: list[tuple[str, str, dict]] = []
    seen_ids: set[str] = set()
    for rec, _ in records(path):
        ts = rec.get("timestamp")
        when = parse_time(ts).astimezone() if ts else None
        if since and when and when < since:
            continue
        msg = rec.get("message") or {}
        if rec.get("type") == "user":
            c = msg.get("content")
            text = c if isinstance(c, str) else next(
                (i.get("text", "") for i in (c or []) if isinstance(i, dict) and i.get("type") == "text"), None)
            if text and not text.startswith("<local-command") and not text.startswith("<command-"):
                turns.append((when.strftime("%m-%d %H:%M") if when else "?", text[:60].replace("\n", " "),
                              dict.fromkeys(FIELDS, 0)))
            continue
        usage = msg.get("usage") if rec.get("type") == "assistant" else None
        if not usage:
            continue
        mid = msg.get("id") or rec.get("uuid")
        if mid in seen_ids:  # one API response can be split over several transcript lines
            continue
        seen_ids.add(mid)
        for k in FIELDS:
            v = usage.get(k) or 0
            total[k] += v
            if turns:
                turns[-1][2][k] += v

    if a.by_turn:
        for t, text, u in turns:
            print(f"{t}  out {u['output_tokens']:>8,}  in(all) {sum(u[k] for k in FIELDS[:3]):>11,}  | {text}")
    print(f"transcript: {path.name}" + (f"  since {a.since}" if a.since else ""))
    for k in FIELDS:
        print(f"  {k:<30} {total[k]:>14,}")
    print(f"  {'TOTAL':<30} {sum(total.values()):>14,}")
    print("  (cache_read tokens are re-reads of earlier context, billed at a fraction of normal input)")


if __name__ == "__main__":
    main()
