"""Where panel messages spend steps and time (reads the panel transcripts only).

    step_breakdown.py <panel projects folder> <since YYYY-MM-DD> [--until YYYY-MM-DD]

Skill upgrade step 1 (baseline 2026-12-13 .. 2026-12-19) and the test week after it: the last block shows how
well the recipe rules are followed (ToolSearch, pictures, build_steps for several edits, skill edits mid-job).
"""
import json, sys, re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(sys.argv[1])
SINCE = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "2026-12-13"
UNTIL = sys.argv[sys.argv.index("--until") + 1] if "--until" in sys.argv else "9999"
EDIT_TOOLS = {"move_faces", "edit_body", "replace_face", "align_faces", "offset_faces", "mirror_body", "delete_body"}
PICTURES = {"capture_view", "capture_drawing"}


def ts(r):
    try:
        return datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00"))
    except Exception:
        return None


def short(p):
    p = (p or "").replace("\\", "/")
    m = re.search(r"/skills/(.*)$", p, re.I)
    return m.group(1) if m else p.split("/")[-1]


turns = []
seen_ids = set()
for f in ROOT.rglob("*.jsonl"):
    if "subagents" in f.parts:
        continue
    cur = None
    last_t = None
    for line in f.open(encoding="utf-8", errors="replace"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("isSidechain"):
            continue
        t = ts(r)
        typ = r.get("type")
        if typ == "system" and r.get("subtype") == "api_error" and cur:
            cur["api_errors"] += 1
        if typ not in ("user", "assistant") or t is None:
            continue
        msg = r.get("message") or {}
        content = msg.get("content")
        if typ == "user":
            is_prompt = isinstance(content, str) or (
                isinstance(content, list) and any(b.get("type") == "text" for b in content if isinstance(b, dict))
                and not any(b.get("type") == "tool_result" for b in content if isinstance(b, dict)))
            text = content if isinstance(content, str) else " ".join(
                b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
            if is_prompt and not text.startswith(("Base directory for this skill", "<")) and "[Request interrupted" not in text:
                if t.isoformat() < SINCE or t.isoformat() >= UNTIL:
                    cur = None
                    continue
                body = text.split("\n", 1)[1] if text.startswith("[Solid Edge:") and "\n" in text else text
                cur = {"file": f.name, "start": t, "end": t, "prompt": body.strip()[:90], "steps": [],
                       "model_s": 0.0, "tool_s": 0.0, "out_tokens": 0, "api_errors": 0, "first_se": None}
                turns.append(cur)
                last_t = t
            elif cur and last_t:
                cur["tool_s"] += (t - last_t).total_seconds()
                cur["end"] = t
                last_t = t
            continue
        if not cur or last_t is None:
            continue
        gap = (t - last_t).total_seconds()
        cur["model_s"] += gap
        cur["end"] = t
        last_t = t
        if msg.get("id") not in seen_ids:
            seen_ids.add(msg.get("id"))
            cur["out_tokens"] += (msg.get("usage") or {}).get("output_tokens", 0) or 0
        for b in content or []:
            if not isinstance(b, dict) or b.get("type") != "tool_use":
                continue
            name, inp = b.get("name", ""), b.get("input") or {}
            if name.startswith("mcp__solid-edge__"):
                kind, what = "solid-edge", name.split("__")[-1]
                if cur["first_se"] is None:
                    cur["first_se"] = (t - cur["start"]).total_seconds()
            elif name.startswith("mcp__kh-vibe__"):
                kind, what = "kh-vibe", name.split("__")[-1]
            elif name == "Read":
                kind, what = "Read", short(inp.get("file_path"))
            elif name == "Skill":
                kind, what = "Skill", inp.get("skill", "")
            elif name in ("Bash", "PowerShell"):
                kind, what = "shell", (inp.get("command") or "")[:70]
            elif name in ("Edit", "Write"):
                kind, what = name, short(inp.get("file_path"))
            elif name in ("Grep", "Glob"):
                kind, what = name, (inp.get("pattern") or "")[:50]
            else:
                kind, what = name, ""
            cur["steps"].append((kind, what, gap))

turns = [t for t in turns if t["steps"] or t["model_s"] > 0]
kinds, reads, skills, se_tools, shells, other = Counter(), Counter(), Counter(), Counter(), Counter(), Counter()
model_before = defaultdict(float)
for t in turns:
    for kind, what, gap in t["steps"]:
        kinds[kind] += 1
        model_before[kind] += gap
        if kind == "Read":
            reads[what] += 1
        elif kind == "Skill":
            skills[what] += 1
        elif kind == "solid-edge":
            se_tools[what] += 1
        elif kind in ("Edit", "Write"):
            other[kind + " " + what] += 1
        elif kind == "shell":
            shells[what] += 1

wall = sum((t["end"] - t["start"]).total_seconds() for t in turns)
model = sum(t["model_s"] for t in turns)
tool = sum(t["tool_s"] for t in turns)
steps = sum(len(t["steps"]) for t in turns)
print(f"turns {len(turns)} since {SINCE}; steps {steps} ({steps/len(turns):.1f}/turn); wall {wall/60:.0f} min")
print(f"model time {model/60:.0f} min ({model/wall:.0%}), tool time {tool/60:.0f} min ({tool/wall:.0%})")
print(f"output tokens {sum(t['out_tokens'] for t in turns):,}; turns with API errors {sum(1 for t in turns if t['api_errors'])}")
fs = [t["first_se"] for t in turns if t["first_se"] is not None]
if fs:
    fs.sort()
    print(f"seconds to the first Solid Edge call: median {fs[len(fs)//2]:.0f}, turns with SE calls {len(fs)}")
print("\nsteps by kind (count, model seconds before them):")
for k, n in kinds.most_common():
    print(f"  {k:14} {n:4}  {model_before[k]/60:6.1f} min")
print("\nfiles read most:")
for k, n in reads.most_common(25):
    print(f"  {n:4}  {k}")
print("\nskills loaded:")
for k, n in skills.most_common():
    print(f"  {n:4}  {k}")
print("\nsolid-edge tools:")
for k, n in se_tools.most_common(20):
    print(f"  {n:4}  {k}")
print("\nedits / writes:")
for k, n in other.most_common(15):
    print(f"  {n:4}  {k}")
print("\nshell commands:")
for k, n in shells.most_common(10):
    print(f"  {n:4}  {k}")
print("\nslowest turns:")
for t in sorted(turns, key=lambda t: (t["end"] - t["start"]).total_seconds(), reverse=True)[:12]:
    w = (t["end"] - t["start"]).total_seconds()
    c = Counter(k for k, _, _ in t["steps"])
    print(f"  {w:5.0f}s model {t['model_s']:4.0f}s steps {len(t['steps']):2} {dict(c)}  | {t['prompt'][:60]}")

# ---- recipe rules (skill upgrade 2026-12-18): rates per message ----
n = len(turns) or 1
ts_per = sum(1 for t in turns for k, _, _ in t["steps"] if k == "ToolSearch") / n
pics = sum(1 for t in turns for k, w, _ in t["steps"] if k == "solid-edge" and w in PICTURES) / n
multi_pic = sum(1 for t in turns if sum(1 for k, w, _ in t["steps"] if k == "solid-edge" and w in PICTURES) > 1)
many_ts = sum(1 for t in turns if sum(1 for k, _, _ in t["steps"] if k == "ToolSearch") > 1)
one_by_one = sum(1 for t in turns if sum(1 for k, w, _ in t["steps"] if k == "solid-edge" and w in EDIT_TOOLS) >= 4)
batched = sum(1 for t in turns if any(k == "solid-edge" and w == "build_steps" for k, w, _ in t["steps"]))


def mid_job_edit(t):
    steps = t["steps"]
    for i, (k, w, _) in enumerate(steps):
        if k in ("Edit", "Write") and w.startswith(".claude/skills/"):
            if any(k2 == "solid-edge" for k2, _, _ in steps[i + 1:]):
                return True
    return False


mid = sum(1 for t in turns if mid_job_edit(t))
print("\nrecipe rules (per message unless noted):")
print(f"  ToolSearch calls       {ts_per:.2f}   messages with 2+ ToolSearch: {many_ts}")
print(f"  pictures               {pics:.2f}   messages with 2+ pictures:   {multi_pic}")
print(f"  4+ single edit calls   {one_by_one} messages (should be ONE build_steps); messages using build_steps: {batched}")
print(f"  skill edited mid-job   {mid} messages (goal 0: lessons at the end)")
