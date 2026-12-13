"""Model comparison runner (measuring plan 2026-12-14, part 2; first written for the speed plan 2026-12-08).

Runs the Claude Code CLI the way the Solid Edge chat panel does (same flags and system note, cwd = the skills
workspace) and sends one task's prompts in ONE conversation. Per prompt it records: seconds to the first
solid-edge call, total seconds, tool counts, tokens, cost (delta of the CLI's running total_cost_usd) and the
final reply (saved for the blind rating of T4 / T5).

Tasks (dev/docs/plans/2026-12-14-measuring-plan.md):
  T0     smoke test: one question, no modeling (cheap; use for a dry run)
  T1     build a nightstand from words (NEW part)
  T2     T1, then "make it 30 wide" in the same chat (T2's row is the measured one)
  T3     drawing of a SAVED test part: views + overall dimensions   (--part = its open file name)
  T4     spec review of a sample PDF                                (--spec = the PDF)
  T5     T4, then the NOTES block in the same chat (T5's row is the measured one)

Solid Edge must be running for T1-T3. Nothing is ever saved by the server; T3 leaves an UNSAVED draft open.

Usage (system or venv Python):
  python dev\\scripts\\measure_chat.py --task T0 --model haiku
  python dev\\scripts\\measure_chat.py --task T2 --model sonnet --run 1
  python dev\\scripts\\measure_chat.py --task T5 --model opus --spec C:\\specs\\sample.pdf
  python dev\\scripts\\measure_chat.py --task T1 --model opus --dry      # print the command, send nothing
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import time
from pathlib import Path

DEV = Path(__file__).resolve().parents[1]
WORKSPACE = DEV.parent / "skills"
RESULTS = DEV / "docs" / "specs" / "2026-12-14-model-comparison.md"
LOGS = DEV / "data" / "measure_logs"

MODELS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}

T1 = ("New part. Build a nightstand in inches: 24 wide, 20 deep, 27 tall, two drawers stacked, on a 4 inch "
      "plinth. Check it.")
T2 = "Make it 30 wide."
T3 = "Make a drawing of {part}: the standard views and the overall dimensions."
T4 = "Review this spec: {spec}"
T5 = "Write the NOTES block for this piece."


def task_prompts(task: str, part: str | None, spec: str | None) -> list[tuple[str, bool]]:
    """(prompt, measured) pairs for one task; set-up prompts are sent but not counted as the task's row."""
    if task == "T0":
        return [("What Solid Edge session is open?", True)]
    if task == "T1":
        return [(T1, True)]
    if task == "T2":
        return [(T1, False), (T2, True)]
    if task == "T3":
        if not part:
            raise SystemExit("T3 needs --part (the saved test part, open in Solid Edge).")
        return [(T3.format(part=part), True)]
    if task in ("T4", "T5"):
        if not spec or not Path(spec).is_file():
            raise SystemExit(f"{task} needs --spec (an existing PDF).")
        first = (T4.format(spec=spec), task == "T4")
        return [first] if task == "T4" else [first, (T5, True)]
    raise SystemExit(f"Unknown task {task}.")


# Copied from addin/SeChatAddIn/ClaudeSession.cs (Allowed, SystemNote, --disallowedTools); keep in step.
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


def build_args(exe: Path, prompt: str, session: str | None, model: str, effort: str | None,
               add_dirs: list[str]) -> list[str]:
    args = [str(exe), "-p", prompt, "--output-format", "stream-json", "--verbose",
            "--permission-mode", "acceptEdits", "--allowedTools", *ALLOWED,
            "--disallowedTools", "AskUserQuestion", "--append-system-prompt", SYSTEM_NOTE, "--model", model]
    if effort:
        args += ["--effort", effort]
    for d in add_dirs:
        args += ["--add-dir", d]
    if session:
        args += ["--resume", session]
    return args


def run_prompt(args: list[str], env: dict, log, cost_before: float) -> dict:
    t0 = time.perf_counter()
    first_se = None
    counts = {"ToolSearch": 0, "Skill": 0, "Read": 0, "solid-edge": 0, "failed": 0, "other": 0}
    skills: list[str] = []
    result: dict = {}
    sid = None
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
            for c in ev.get("message", {}).get("content", []):
                if c.get("type") != "tool_use":
                    continue
                name = c.get("name", "")
                if name.startswith("mcp__solid-edge__"):
                    counts["solid-edge"] += 1
                    if first_se is None:
                        first_se = now
                elif name in counts:
                    counts[name] += 1
                    if name == "Skill":
                        skills.append(str((c.get("input") or {}).get("skill", "")))
                else:
                    counts["other"] += 1
        elif ev.get("type") == "user":
            for c in ev.get("message", {}).get("content", []) or []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("is_error"):
                    counts["failed"] += 1
        elif ev.get("type") == "result":
            result = ev
    p.wait()
    err = p.stderr.read()
    if err.strip():
        log.write(f"STDERR: {err}\n")
    usage = result.get("usage", {})
    total = result.get("total_cost_usd") or 0.0
    cost = total - cost_before   # --resume restores the chat's running total (checked 2026-12-13)
    return {
        "session": sid,
        "first_se_s": round(first_se, 1) if first_se is not None else None,
        "total_s": round(time.perf_counter() - t0, 1),
        **counts,
        "skills": ",".join(s for s in skills if s) or "-",
        "tokens_in": sum(usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                     "cache_read_input_tokens")),
        "tokens_out": usage.get("output_tokens", 0),
        "cost_usd": round(cost, 4),
        "running_total": total,
        "steps": result.get("num_turns"),
        "ok": not result.get("is_error", True),
        "reply": result.get("result", ""),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, choices=["T0", "T1", "T2", "T3", "T4", "T5"])
    ap.add_argument("--model", required=True, choices=sorted(MODELS))
    ap.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--run", type=int, default=1, help="run number (1, 2, ...) for the table")
    ap.add_argument("--part", help="T3: the saved test part's file name (open in Solid Edge)")
    ap.add_argument("--spec", help="T4 / T5: the spec PDF")
    ap.add_argument("--dry", action="store_true", help="print the commands only")
    a = ap.parse_args()
    prompts = task_prompts(a.task, a.part, a.spec)
    model = MODELS[a.model]
    add_dirs = [str(Path(a.spec).resolve().parent)] if a.spec else []
    exe = find_claude()
    if a.dry:
        print(f"cwd: {WORKSPACE}")
        for prompt, measured in prompts:
            args = build_args(exe, prompt, "<session>" if prompt != prompts[0][0] else None, model, a.effort, add_dirs)
            print(("MEASURED " if measured else "setup    ") + subprocess.list2cmdline(args)[:400])
        return
    env = dict(os.environ)
    env.pop("BUN_INSPECT", None)   # inherited from an IDE shell: the child would try to open the same debugger port
    LOGS.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now()
    name = f"{stamp:%Y%m%d-%H%M%S}-{a.task}-{a.model}-r{a.run}"
    log_path = LOGS / f"{name}.log"
    session, running, measured_rows = None, 0.0, []
    with open(log_path, "w", encoding="utf-8") as log:
        for prompt, measured in prompts:
            log.write(f"=== {'MEASURED' if measured else 'setup'}: {prompt}\n")
            r = run_prompt(build_args(exe, prompt, session, model, a.effort, add_dirs), env, log, running)
            session, running = r["session"] or session, r["running_total"]
            print(f"{'MEASURED' if measured else 'setup'}: " +
                  json.dumps({k: v for k, v in r.items() if k != "reply"}), flush=True)
            if measured:
                measured_rows.append(r)
    reply_path = LOGS / f"{name}.reply.md"
    reply_path.write_text("\n\n---\n\n".join(r["reply"] for r in measured_rows), encoding="utf-8")
    cols = ["first_se_s", "total_s", "solid-edge", "failed", "ToolSearch", "Skill", "Read", "other", "skills",
            "tokens_in", "tokens_out", "cost_usd", "steps", "ok"]
    if not RESULTS.exists():
        RESULTS.write_text(
            "# Model comparison (measuring plan 2026-12-14)\n\nOne row per measured prompt, written by "
            "dev/scripts/measure_chat.py. cost_usd = this prompt only; first_se_s = seconds to the first "
            "solid-edge call. Quality is rated separately (replies in dev/data/measure_logs/*.reply.md).\n\n"
            "| when | task | model | effort | run | " + " | ".join(cols) + " |\n" +
            "|---" * (len(cols) + 5) + "|\n", encoding="utf-8")
    with open(RESULTS, "a", encoding="utf-8") as f:
        for r in measured_rows:
            f.write(f"| {stamp:%m-%d %H:%M} | {a.task} | {a.model} | {a.effort or 'default'} | {a.run} | " +
                    " | ".join(str(r[c]) for c in cols) + " |\n")
    print(f"\nResults: {RESULTS}\nLog: {log_path}\nReply: {reply_path}")


if __name__ == "__main__":
    main()
