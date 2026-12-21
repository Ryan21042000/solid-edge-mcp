"""Per-task measure of the chat panel (one chat = one job): minutes, cost, steps, failed calls; vs the baseline.

    panel_tasks.py [day YYYY-MM-DD, default today] [--since YYYY-MM-DD]

Reads the panel's usage log (%LOCALAPPDATA%\\SolidEdgeMCP\\usage\\turns.jsonl) and, for the failed calls, the
panel transcripts. Baseline = the old skills, 2026-12-13 .. 2026-12-18 13:25 local (skill rewrite time).
Skill upgrade test week (plan dev/docs/plans/2026-12-21-skill-upgrade.md).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from collections import OrderedDict
from pathlib import Path

DATA = Path(os.environ.get("SE_MCP_DATA") or Path(os.environ["LOCALAPPDATA"]) / "SolidEdgeMCP")
USAGE = DATA / "usage" / "turns.jsonl"
PROJECTS = DATA / "claude" / "projects"
BASELINE = ("2026-12-13", "2026-12-18T13:25")
DRAWING_SKILLS = {"drawings", "shop-drawing", "drawing-check"}

args = [a for a in sys.argv[1:] if not a.startswith("--")]
day = args[0] if args else dt.date.today().isoformat()
since = sys.argv[sys.argv.index("--since") + 1] if "--since" in sys.argv else day
until = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()

rows = [json.loads(line) for line in USAGE.open(encoding="utf-8") if line.strip()]


def per_chat(sel: list[dict]) -> OrderedDict:
    out: OrderedDict = OrderedDict()
    for r in sel:
        c = out.setdefault(r["chat"], dict(title=r["title"][:55], start=r["time"][5:16].replace("T", " "), msgs=0,
                                           cost=0.0, wall=0.0, steps=0, se=0, out=0, failed=0, models=set(),
                                           skills=set()))
        c["msgs"] += 1
        c["cost"] += r["cost_usd"]
        c["wall"] += r["wall_s"]
        c["steps"] += r["steps"]
        c["se"] += r["se_calls"]
        c["out"] += r["tokens_out"]
        c["failed"] += r["failed"]
        c["models"].add(r["model_choice"])
        c["skills"].update(r["skills"])
    return out


def totals(name: str, sel: list[dict]) -> None:
    if not sel:
        print(f"{name}: no messages")
        return
    n = len(sel)
    print(f"{name}: {n} messages, {len(per_chat(sel))} chats | per message ${sum(r['cost_usd'] for r in sel) / n:.3f}, "
          f"{sum(r['wall_s'] for r in sel) / n / 60:.2f} min, {sum(r['steps'] for r in sel) / n:.1f} steps, "
          f"{sum(r['tokens_out'] for r in sel) / n / 1000:.1f}k out | total ${sum(r['cost_usd'] for r in sel):.2f}, "
          f"{sum(r['wall_s'] for r in sel) / 60:.1f} min")


now = [r for r in rows if since <= r["time"] < until]
base = [r for r in rows if BASELINE[0] <= r["time"] < BASELINE[1]]

print(f"## Panel tasks {since}" + (f" .. {day}" if since != day else ""))
print("| Start | Task | Msgs | Min | Cost | Steps | SE calls | Failed | Model | Skills |")
print("|---|---|---|---|---|---|---|---|---|---|")
for c in per_chat(now).values():
    print(f"| {c['start']} | {c['title']} | {c['msgs']} | {c['wall'] / 60:.1f} | ${c['cost']:.2f} | {c['steps']} | "
          f"{c['se']} | {c['failed']} | {','.join(sorted(c['models']))} | {','.join(sorted(c['skills']))} |")
print()
totals("NEW skills", now)
totals("BASELINE (old skills)", base)


def avg_task(sel: list[dict], label: str) -> None:
    chats = [c for c in per_chat(sel).values() if c["skills"] & DRAWING_SKILLS and "casegoods" in c["skills"]]
    if chats:
        print(f"{label} 'model to match spec' (casegoods + drawings) chats: {len(chats)}, per chat "
              f"${sum(c['cost'] for c in chats) / len(chats):.2f}, {sum(c['wall'] for c in chats) / len(chats) / 60:.1f} min")


avg_task(now, "NEW")
avg_task(base, "BASELINE")

# failed calls (from the transcripts of the chats in the period)
chat_ids = set(per_chat(now))
print("\nFailed calls:")
for f in PROJECTS.glob("*/*.jsonl"):
    if f.stem not in chat_ids and not any(cid in f.read_text(encoding="utf-8", errors="replace")[:4000]
                                          for cid in chat_ids):
        continue
    names: dict[str, str] = {}
    for line in f.open(encoding="utf-8", errors="replace"):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        t = r.get("timestamp", "")
        content = (r.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for b in content:
            if b.get("type") == "tool_use":
                names[b["id"]] = b["name"].split("__")[-1]
            elif b.get("type") == "tool_result" and b.get("is_error"):
                text = b.get("content")
                text = text if isinstance(text, str) else " ".join(x.get("text", "") for x in text if isinstance(x, dict))
                print(f"- {f.stem[:8]} {t[11:16]}Z {names.get(b['tool_use_id'], '?')}: {text[:160].replace(chr(10), ' ')}")
