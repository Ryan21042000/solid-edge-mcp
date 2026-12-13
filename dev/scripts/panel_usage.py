"""Weekly usage report from the chat panel's log (measuring plan 2026-12-14, parts 1 and 3).

Panel 0.13.0+ appends one row per answered message to %LOCALAPPDATA%\\SolidEdgeMCP\\usage\\turns.jsonl (env
SE_MCP_DATA overrides the folder). This script groups the rows into chats, gives each chat a task type from the
skills it used, and writes a markdown report: totals, cost / minutes per task type and per model, the costliest
chats, and the chats with failed tool calls. The same numbers are on the panel's Usage page; this is the record
for the weekly write-up.

Usage (system Python):
  python dev\\scripts\\panel_usage.py                 # last 7 days -> dev/docs/specs/usage-<today>.md
  python dev\\scripts\\panel_usage.py --days 30 --print
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from collections import defaultdict
from pathlib import Path

DEV = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("SE_MCP_DATA") or Path(os.environ["LOCALAPPDATA"]) / "SolidEdgeMCP")
LOG = DATA / "usage" / "turns.jsonl"

# Same order as the panel (chat.html TASKS): the first skill found names the task.
TASKS = [("casegoods", "Build"), ("seating", "Build"), ("edit-part", "Edit"), ("drawings", "Drawing"),
         ("docs-review", "Review"), ("shop-drawing", "Notes"), ("drawing-check", "QC"), ("standards", "Standards")]


def task_of(skills: set[str]) -> str:
    return next((v for k, v in TASKS if k in skills), "Other")


def short_model(m: str | None) -> str:
    m = (m or "").lower()
    return next((n.capitalize() for n in ("opus", "sonnet", "haiku", "fable") if n in m), m or "?")


def load(days: int) -> list[dict]:
    if not LOG.exists():
        raise SystemExit(f"No usage log yet: {LOG}")
    since = (dt.date.today() - dt.timedelta(days=days - 1)).isoformat() if days > 0 else ""
    rows = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("time", "") >= since:
            rows.append(r)
    return rows


def chats_of(rows: list[dict]) -> list[dict]:
    chats: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: r["time"]):
        c = chats.setdefault(r.get("chat") or r.get("session") or "?", {
            "title": r.get("title") or "(untitled)", "first": r["time"], "model": r.get("model"), "turns": 0,
            "cost": 0.0, "unknown_cost": 0, "wall": 0.0, "se": 0, "failed": 0, "errors": 0, "skills": set()})
        c["turns"] += 1
        if r.get("cost_usd") is None:
            c["unknown_cost"] += 1
        else:
            c["cost"] += float(r["cost_usd"])
        c["wall"] += float(r.get("wall_s") or 0)
        c["se"] += int(r.get("se_calls") or 0)
        c["failed"] += int(r.get("failed") or 0)
        c["errors"] += 1 if r.get("error") else 0
        c["model"] = r.get("model") or c["model"]
        c["title"] = r.get("title") or c["title"]
        c["last"] = r["time"]
        c["skills"].update(str(s).split(":")[-1] for s in r.get("skills") or [])
    for c in chats.values():
        c["task"] = task_of(c["skills"])
    return sorted(chats.values(), key=lambda c: c["last"], reverse=True)


def group_table(chats: list[dict], key: str, label: str) -> list[str]:
    g: dict[str, list[dict]] = defaultdict(list)
    for c in chats:
        g[short_model(c["model"]) if key == "model" else c[key]].append(c)
    out = [f"| {label} | chats | messages | cost USD | avg cost / chat | avg min / chat | SE calls | failed |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k, cs in sorted(g.items(), key=lambda kv: -sum(c["cost"] for c in kv[1])):
        cost = sum(c["cost"] for c in cs)
        out.append(f"| {k} | {len(cs)} | {sum(c['turns'] for c in cs)} | {cost:.2f} | {cost / len(cs):.2f} | "
                   f"{sum(c['wall'] for c in cs) / 60 / len(cs):.1f} | {sum(c['se'] for c in cs)} | "
                   f"{sum(c['failed'] for c in cs)} |")
    return out


def report(rows: list[dict], days: int) -> str:
    chats = chats_of(rows)
    cost = sum(c["cost"] for c in chats)
    unknown = sum(c["unknown_cost"] for c in chats)
    period = f"last {days} days" if days else "all time"
    lines = [f"# Panel usage, {period} (to {dt.date.today():%Y-%m-%d})", "",
             f"Source: `{LOG}` (panel 0.13.0+). {len(chats)} chats, {len(rows)} messages, "
             f"{cost:.2f} USD, {sum(c['wall'] for c in chats) / 60:.0f} min of answers"
             + (f"; {unknown} messages without a cost (chats older than the log, reopened)" if unknown else "")
             + ".", "", "## By task", "", *group_table(chats, "task", "task"),
             "", "## By model", "", *group_table(chats, "model", "model"), "",
             "## Costliest chats", "", "| chat | last | task | model | msgs | min | cost USD | SE | failed |",
             "|---|---|---|---|---:|---:|---:|---:|---:|"]
    for c in sorted(chats, key=lambda c: -c["cost"])[:10]:
        lines.append(f"| {c['title'][:60]} | {c['last'][:16].replace('T', ' ')} | {c['task']} | "
                     f"{short_model(c['model'])} | {c['turns']} | {c['wall'] / 60:.1f} | {c['cost']:.2f} | "
                     f"{c['se']} | {c['failed']} |")
    bad = [c for c in chats if c["failed"] or c["errors"]]
    lines += ["", "## Chats with failed calls or errors", ""]
    lines += [f"- {c['title'][:60]} ({c['last'][:10]}, {c['task']}): {c['failed']} failed calls, "
              f"{c['errors']} error answers" for c in bad] or ["None."]
    lines += ["", "Details per failure: `<data>\\logs\\problems.log`.", ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7, help="0 = all")
    ap.add_argument("--print", action="store_true", help="print only, write no file")
    a = ap.parse_args()
    text = report(load(a.days), a.days)
    if a.print:
        print(text)
        return
    out = DEV / "docs" / "specs" / f"usage-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(text, encoding="utf-8")
    print(f"Written: {out}")


if __name__ == "__main__":
    main()
