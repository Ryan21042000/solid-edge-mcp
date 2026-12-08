"""Measure how fast a panel-like chat reaches Solid Edge (speed plan 2026-12-08, Task 1).

Runs the Claude Code CLI the way the Solid Edge chat panel does (same flags, same system note, cwd = the design
workspace), sends a fixed set of prompts in ONE conversation and records per prompt: seconds to the first
solid-edge tool call, total seconds, counts of ToolSearch / Skill / Read / solid-edge calls / list_bodies, tokens.
Results are appended to dev/docs/specs/2026-12-08-speed-measurements.md and printed.

The prompts build a NEW part (never touch saved files). Solid Edge must be running.

Usage (system or venv Python):
  python dev\\scripts\\measure_chat.py --label baseline
  python dev\\scripts\\measure_chat.py --label tools-upfront --env ENABLE_TOOL_SEARCH=false
  python dev\\scripts\\measure_chat.py --label x --prompts 1      # only the first prompt
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import time
from pathlib import Path

WORKSPACE = Path(r"C:\RYAN\Design Engineer")
RESULTS = Path(__file__).resolve().parents[1] / "docs" / "specs" / "2026-12-08-speed-measurements.md"
LOGS = Path(__file__).resolve().parents[1] / "data" / "measure_logs"

PROMPTS = [
    "What Solid Edge session is open?",
    "New part. Build an open bookcase in inches: 36 wide, 12 deep, 48 tall, 3/4 thick panels: Side L, Side R, Top, "
    "Bottom, Shelf 1, Shelf 2, and a 1/4 Back. Check it.",
    "Make it 30 wide, then move Shelf 1 up 2 inches.",
]

# Copied from addin/SeChatAddIn/ClaudeSession.cs (Allowed, SystemNote, --disallowedTools).
ALLOWED = ["mcp__solid-edge", "Read", "Glob", "Grep", "Skill", "ToolSearch", "TodoWrite", "Bash", "PowerShell"]
SYSTEM_NOTE = (
    "You are running inside a docked chat panel in Solid Edge. The user sees only your text replies in a "
    "narrow panel: keep them short and plain. Tool calls are shown as one line each. The AskUserQuestion "
    "tool doesn't work in this panel: never stop to ask - choose a sensible default, go on, and say what you "
    "chose; if you truly can't go on, ask in plain text and end your reply. The user's request IS their "
    "permission: never ask \"shall I?\" before doing what they asked. Editing a SAVED (Teamcenter) part "
    "they asked you to change: call allow_editing(confirm=\"EDIT SAVED PARTS\", document=...) without "
    "asking, then make the change. It lasts until Solid Edge closes (all chats).")


def find_claude() -> Path:
    ext = Path.home() / ".vscode" / "extensions"
    found = sorted(ext.glob("anthropic.claude-code-*/resources/native-binary/claude.exe"),
                   key=lambda p: p.stat().st_mtime)
    if not found:
        raise SystemExit("claude.exe not found under the VS Code extensions.")
    return found[-1]


def run_prompt(exe: Path, prompt: str, session: str | None, env: dict, log) -> dict:
    args = [str(exe), "-p", prompt, "--output-format", "stream-json", "--verbose",
            "--permission-mode", "acceptEdits", "--allowedTools", *ALLOWED,
            "--disallowedTools", "AskUserQuestion", "--append-system-prompt", SYSTEM_NOTE]
    if session:
        args += ["--resume", session]
    t0 = time.perf_counter()
    first_se = None
    counts = {"ToolSearch": 0, "Skill": 0, "Read": 0, "solid-edge": 0, "list_bodies": 0, "other": 0}
    first_usage = None
    result = {}
    sid = session
    p = subprocess.Popen(args, cwd=WORKSPACE, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    for line in p.stdout:
        now = time.perf_counter() - t0
        log.write(f"{now:8.2f} {line}")
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        sid = ev.get("session_id") or sid
        if ev.get("type") == "assistant":
            msg = ev.get("message", {})
            if first_usage is None and msg.get("usage"):
                first_usage = msg["usage"]
            for c in msg.get("content", []):
                if c.get("type") != "tool_use":
                    continue
                name = c.get("name", "")
                if name.startswith("mcp__solid-edge__"):
                    counts["solid-edge"] += 1
                    if first_se is None:
                        first_se = now
                    if name.endswith("__list_bodies"):
                        counts["list_bodies"] += 1
                elif name in counts:
                    counts[name] += 1
                else:
                    counts["other"] += 1
        elif ev.get("type") == "result":
            result = ev
    p.wait()
    err = p.stderr.read()
    if err.strip():
        log.write(f"STDERR: {err}\n")
    usage = result.get("usage", {})
    fu = first_usage or {}
    return {
        "session": sid,
        "first_se_s": round(first_se, 1) if first_se is not None else None,
        "total_s": round(time.perf_counter() - t0, 1),
        **counts,
        "first_turn_ctx": sum(fu.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                       "cache_read_input_tokens")),
        "tokens_in": sum(usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                     "cache_read_input_tokens")),
        "tokens_out": usage.get("output_tokens", 0),
        "cost_usd": result.get("total_cost_usd"),
        "turns": result.get("num_turns"),
        "ok": not result.get("is_error", True),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--env", action="append", default=[], help="KEY=VALUE for the claude process")
    ap.add_argument("--prompts", type=int, default=len(PROMPTS), help="run only the first N prompts")
    a = ap.parse_args()
    env = dict(os.environ)
    env.pop("BUN_INSPECT", None)   # inherited from an IDE shell: the child would try to open the same debugger port
    for kv in a.env:
        k, _, v = kv.partition("=")
        env[k] = v
    exe = find_claude()
    LOGS.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    log_path = LOGS / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{a.label}.log"
    rows = []
    session = None
    with open(log_path, "w", encoding="utf-8") as log:
        for i, prompt in enumerate(PROMPTS[:a.prompts], 1):
            log.write(f"=== prompt {i}: {prompt}\n")
            r = run_prompt(exe, prompt, session, env, log)
            session = r["session"]
            rows.append((i, r))
            print(f"prompt {i}: {r}", flush=True)
    cols = ["first_se_s", "total_s", "ToolSearch", "Skill", "Read", "solid-edge", "list_bodies", "other",
            "first_turn_ctx", "tokens_in", "tokens_out", "cost_usd", "turns", "ok"]
    lines = [f"\n## {a.label} ({stamp}; env: {' '.join(a.env) or 'default'}; CLI {exe.parts[-4]})\n",
             "| prompt | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for i, r in rows:
        lines.append(f"| {i} | " + " | ".join(str(r[c]) for c in cols) + " |")
    lines.append(f"\nLog: `{log_path.relative_to(log_path.parents[2])}`\n")
    if not RESULTS.exists():
        RESULTS.write_text("# Speed measurements (plan 2026-12-08)\n\nPrompts: see dev/scripts/measure_chat.py. "
                           "first_se_s = seconds to the first solid-edge call; first_turn_ctx = tokens in the "
                           "first request's context.\n", encoding="utf-8")
    with open(RESULTS, "a", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
