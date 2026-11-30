"""Runtime stats from the server's calls.log (every tool call, read + write, with ms in Solid Edge).

Usage (server venv or any Python 3.11):
    python dev/scripts/runtime_stats.py [--since 2026-12-01] [--split-min 60] [--log <path to calls.log>]

A "session" = calls with no gap longer than --split-min minutes. Per session:
  calls (read / write), wall time, time inside Solid Edge (sum of ms), and the gaps BETWEEN calls bucketed:
  < 15 s (Claude's quick turns), 15 s - 5 min (Claude thinking / reading images), > 5 min (user review / long turns).
Then the tools that used the most Solid Edge time. See dev/docs/optimization_plan.md for the baseline table.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from collections import defaultdict
from pathlib import Path


def default_log() -> Path:
    data = os.environ.get("SE_MCP_DATA") or Path(os.environ["LOCALAPPDATA"]) / "SolidEdgeMCP"
    return Path(data) / "logs" / "calls.log"


def load(path: Path, since: dt.datetime | None) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            r["t"] = dt.datetime.fromisoformat(r["ts"])
        except (ValueError, KeyError):
            continue
        if since is None or r["t"] >= since:
            rows.append(r)
    rows.sort(key=lambda r: r["t"])
    return rows


def sessions(rows: list[dict], split_min: float) -> list[list[dict]]:
    out: list[list[dict]] = []
    for r in rows:
        if out and (r["t"] - out[-1][-1]["t"]).total_seconds() <= split_min * 60:
            out[-1].append(r)
        else:
            out.append([r])
    return out


def mins(s: float) -> str:
    return f"{s / 60:.1f} min"


def report(sess: list[dict]) -> str:
    start, end = sess[0]["t"], sess[-1]["t"] + dt.timedelta(milliseconds=sess[-1]["ms"])
    wall = (end - start).total_seconds()
    se = sum(r["ms"] for r in sess) / 1000
    gaps = {"<15s": 0.0, "15s-5min": 0.0, ">5min": 0.0}
    for a, b in zip(sess, sess[1:]):
        g = (b["t"] - a["t"]).total_seconds() - a["ms"] / 1000
        if g <= 0:
            continue
        gaps["<15s" if g < 15 else "15s-5min" if g < 300 else ">5min"] += g
    reads = sum(1 for r in sess if r["kind"] == "read")
    fails = sum(1 for r in sess if not r["ok"])
    return (f"{start:%Y-%m-%d %H:%M} | {len(sess)} calls ({reads} read, {len(sess) - reads} write, {fails} failed) | "
            f"wall {mins(wall)} | in SE {mins(se)} | gaps <15s {mins(gaps['<15s'])}, "
            f"15s-5min {mins(gaps['15s-5min'])}, >5min {mins(gaps['>5min'])}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", type=Path, default=None)
    ap.add_argument("--since", default=None, help="YYYY-MM-DD[THH:MM]")
    ap.add_argument("--split-min", type=float, default=60)
    a = ap.parse_args()
    path = a.log or default_log()
    if not path.exists():
        print(f"No calls.log yet at {path} (written by server 0.3.0+ on every tool call).")
        return
    rows = load(path, dt.datetime.fromisoformat(a.since) if a.since else None)
    if not rows:
        print("No calls in range.")
        return
    for s in sessions(rows, a.split_min):
        print(report(s))
    per_tool: dict[str, list[int]] = defaultdict(list)
    for r in rows:
        per_tool[r["tool"]].append(r["ms"])
    print("\nTool                 calls   total SE   mean")
    for tool, ms in sorted(per_tool.items(), key=lambda kv: -sum(kv[1]))[:15]:
        print(f"{tool:20} {len(ms):5}   {sum(ms) / 1000:7.1f} s  {sum(ms) / len(ms) / 1000:5.2f} s")


if __name__ == "__main__":
    main()
