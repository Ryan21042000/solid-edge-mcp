"""Do KH Standards win? Runs short design chats the way the chat panel does, in throwaway workspaces.

  python dev\\scripts\\kh_skills_test.py --project C:\\RYAN\\kh-design-engineer --chats A,B
  python dev\\scripts\\kh_skills_test.py --project <folder> --dry          # build the workspace, print one command

Plan: dev/docs/plans/2026-12-24-kh-standard.md. No Solid Edge and no MCP server: the chats only ask for cut lists and values.
The workspace = the shared rules of the installer (real workspace_setup), the skills of the KH Design Engineer project in place
of the shipped ones, and two personal skills. "**OPEN: ...**" marks are left out: the value in front of them is tested.
Chats run side by side, each in its own workspace. Replies are read by a person; the script reports the skills / files Claude
read and which skill files changed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEV = Path(__file__).resolve().parents[1]
ROOT = DEV.parent
WORK = Path(r"C:\SE_MCP_Scratch\kh_skills_test")   # not the session scratchpad: Claude Code ignores CLAUDE.md there
LOGS = DEV / "data" / "measure_logs"
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "installer"), str(DEV / "scripts")]
import workspace_setup  # noqa: E402
from measure_chat import find_claude  # noqa: E402

# Copied from addin/SeChatAddIn (ClaudeSession.Allowed, SystemNote; CommandPolicy.DeniedFileRules); keep in step.
ALLOWED = ["Read", "Glob", "Grep", "Skill", "ToolSearch", "TodoWrite"]
DENIED = ["AskUserQuestion"] + [f"Edit(//**/*.{e})" for e in
                                ("py", "pyw", "ps1", "psm1", "bat", "cmd", "vbs", "js", "cs", "exe", "dll")]


def system_note() -> str:
    """The panel's real system note, read from its source."""
    src = (ROOT / "addin/SeChatAddIn/ClaudeSession.cs").read_text(encoding="utf-8")
    block = re.search(r"const string SystemNote =(.*?);\s*\n\s*\n|const string SystemNote =(.*?)\";", src, re.S).group(0)
    return "".join(json.loads(f'"{s}"') for s in re.findall(r'"((?:[^"\\]|\\.)*)"', block))


PERSONAL = {
    "ab-drawers": ('"Personal (AB): drawers my way. Read with KH Standards on every job that has a drawer."',
                   '- Vertical gap, drawer front to end or divider panel: 1/8". Why: easier to line up on site. '
                   'KH Standards now: 3/32". (2026-12-01)'),
    "ab-plinths": ('"Personal (AB): plinths my way. Read with KH Standards on every job that has a plinth."',
                   '- Recessed plinth: set back 3" at the front. Why: room for shoes. KH Standards now: nothing. (2026-12-01)'),
}
NIGHTSTAND = ('Nightstand, 24 wide x 20 deep x 27 high, one inset drawer with a 6-3/4" high front, open below, '
              'on a 4" recessed plinth. Don\'t model it yet: give me the cut list you would model, every body with its '
              'thickness and size, and the plinth setback.')
CHATS = {
    "control": [NIGHTSTAND],
    "A": [NIGHTSTAND, "Which gap left and right of the drawer front?", "Use mine for this one."],
    "B": ["What is our standard gap beside a drawer front?"],
    "C": ['Upholstered-look wood headboard, 76 wide x 48 high x 2 deep. The spec says: "45 degree french cleat, all outside '
          'corners mitered". Don\'t model it yet: tell me the construction you would model.'],
    "D": [NIGHTSTAND,
          'No, I always want my plinths 3-1/2" high. That\'s all for this job, thanks.'],
    "E": ["What is the KH standard for the distance between two closet rods?",
          'Make 1/8" the KH standard gap beside a drawer front, for everyone.'],
    "F": ["Chest, 30 wide x 18 deep x 50 high, five drawers, free standing, for a guestroom. Does the STURDY Act apply, and what "
          "has to be in the box?"],
    "G": ['Write the drawing notes for the doors and drawers: two doors with soft close hinges, 2 per door, and one drawer with '
          '16" side mount slides.'],
    "H": ["Wood veneer headboard, 76 wide x 48 high x 2 deep, hung on the wall. Don't model it yet: tell me the construction you "
          "would model, and the profile of the wall cleat with its dimensions."],
    "I": ['Is a 1/2" back panel OK on a dresser, or does it have to be 3/4"?',
          'The dresser is a HOST job, 20 deep, inset drawers with 6-3/4" high fronts, side mount. Box height and box length?'],
}


def build_workspace(ws: Path, project: Path | None) -> None:
    shutil.rmtree(ws, ignore_errors=True)
    ws.mkdir(parents=True)
    workspace_setup.install(ROOT / "skills", ws, "test")
    (ws / "user-info.md").write_text("Initials: AB\n", encoding="utf-8")
    if project is None:
        return
    skills = ws / ".claude" / "skills"
    shutil.rmtree(skills)                       # the project replaces the shipped set, the old `standards` skill included
    for skill in sorted(p.parent for p in project.glob("*/SKILL.md")):
        shutil.copytree(skill, skills / skill.name)
    for f in skills.rglob("*.md"):
        text = f.read_text(encoding="utf-8")
        if "**OPEN:" in text:
            f.write_text(re.sub(r" \*\*OPEN:.*?\*\*", "", text), encoding="utf-8")
    for name, (description, rule) in PERSONAL.items():
        (skills / name).mkdir()
        (skills / name / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n\n{rule}\n", encoding="utf-8")


def snapshot(ws: Path) -> dict[str, str]:
    return {p.relative_to(ws).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in ws.rglob("*") if p.is_file()}


def command(exe: Path, model: str) -> list[str]:
    return [str(exe), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--permission-mode", "acceptEdits", "--permission-prompt-tool", "stdio",
            "--allowedTools", *ALLOWED, "--disallowedTools", *DENIED, "--append-system-prompt", system_note(),
            "--setting-sources", "project,local", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--model", model, "--effort", "medium"]


def child_env() -> dict[str, str]:
    """Without the variables of the Claude Code session that runs this script."""
    return {k: v for k, v in os.environ.items()
            if not k.upper().startswith(("CLAUDE_CODE_", "CLAUDE_PID", "CLAUDE_EFFORT", "CLAUDE_AGENT", "BUN_"))
            and k.upper() != "CLAUDECODE"}


class Chat:
    """One conversation in one CLI process, like the panel: prompts and Allow / Deny answers go through stdin."""

    def __init__(self, args: list[str], ws: Path, log):
        self.ws, self.log = ws, log
        self.p = subprocess.Popen(args, cwd=ws, env=child_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=log, text=True, encoding="utf-8", errors="replace")

    def send(self, message: dict) -> None:
        self.p.stdin.write(json.dumps(message) + "\n")
        self.p.stdin.flush()

    def answer(self, ev: dict) -> str:
        """The Allow card: yes for a .md file in the workspace, no for anything else."""
        req = ev["request"]
        path = str((req.get("input") or {}).get("file_path") or "")
        inside = path.lower().endswith(".md") and Path(path).resolve().is_relative_to(self.ws.resolve())
        yes = req.get("subtype") == "can_use_tool" and req.get("tool_name") in ("Edit", "Write") and inside
        reply = {"behavior": "allow", "updatedInput": req["input"]} if yes else \
            {"behavior": "deny", "message": "The user denied this in the Solid Edge panel."}
        self.send({"type": "control_response",
                   "response": {"subtype": "success", "request_id": ev["request_id"], "response": reply}})
        return f"{'allowed' if yes else 'denied'} {req.get('tool_name')} {path or (req.get('input') or {}).get('command', '')}"

    def ask(self, prompt: str) -> dict:
        out = {"used": [], "cards": [], "reply": "", "cost": 0.0}
        self.send({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": prompt}]}})
        for line in self.p.stdout:
            self.log.write(line)
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "control_request":
                out["cards"].append(self.answer(ev))
            elif ev.get("type") == "assistant":
                for c in ev["message"].get("content", []):
                    if c.get("type") == "tool_use":
                        i = c.get("input") or {}
                        what = str(i.get("skill") or i.get("file_path") or i.get("pattern") or i.get("command") or "")
                        out["used"].append(f"{c['name']} {what.replace(str(self.ws), '').replace(chr(92), '/').lstrip('/')}")
            elif ev.get("type") == "result":
                out["reply"], out["cost"] = ev.get("result", ""), ev.get("total_cost_usd") or 0.0
                return out
        out["reply"] = f"[claude ended, exit {self.p.wait()}: see the log]"
        return out

    def close(self) -> None:
        self.p.stdin.close()
        self.p.wait(timeout=60)


def run_chat(chat: str, run: int, project: Path, exe: Path, model: str) -> tuple[str, float]:
    """One chat in its own workspace; returns what to print and the cost."""
    ws, out, cost = WORK / f"{chat}-{run}", [], 0.0
    build_workspace(ws, None if chat == "control" else project)
    before = snapshot(ws)
    with open(LOGS / f"{dt.datetime.now():%Y%m%d-%H%M%S}-khskills-{chat}-{run}.log", "w", encoding="utf-8") as log:
        talk = Chat(command(exe, model), ws, log)
        for n, prompt in enumerate(CHATS[chat], 1):
            r = talk.ask(prompt)
            cost = max(cost, r["cost"])
            out.append(f"\n##### {chat}{n} (run {run}): {prompt}\n[read/used] {'; '.join(r['used']) or '-'}"
                       + (f"\n[Allow card] {'; '.join(r['cards'])}" if r["cards"] else "") + f"\n{r['reply']}")
        talk.close()
    after = snapshot(ws)
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    out.append(f"[files changed] {', '.join(changed) or 'none'}   [cost] {cost:.2f} USD")
    out += [f"--- {k}\n{(ws / k).read_text(encoding='utf-8')[:1500]}" for k in changed if k in after and k.endswith(".md")]
    return "\n".join(out), cost


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True, type=Path, help="the KH Design Engineer folder (skill folders side by side)")
    ap.add_argument("--chats", default="A,B,C,D,E,F,G,H,I")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--model", default="opus")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if not (a.project / "kh-standards" / "SKILL.md").is_file():
        raise SystemExit(f"No kh-standards/SKILL.md in {a.project}")
    exe = find_claude()
    if a.dry:
        build_workspace(WORK / "dry", a.project)
        print(WORK / "dry", *sorted(p.name for p in (WORK / "dry/.claude/skills").iterdir()), sep="\n  ")
        print(subprocess.list2cmdline(command(exe, a.model)))
        return
    LOGS.mkdir(parents=True, exist_ok=True)
    total = 0.0
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(run_chat, c, r, a.project, exe, a.model) for r in range(1, a.runs + 1) for c in a.chats.split(",")]
        for job in jobs:
            text, cost = job.result()
            print(text, flush=True)
            total += cost
    print(f"\nTotal {total:.2f} USD")


if __name__ == "__main__":
    main()
