"""GENERIC PIECE BUILDER: a piece = ONE JSON spec (no per-piece Python, user decision 2026-11-28). The spec is the
list of solid-edge server tool calls with their arguments - the same calls you would make one by one through
MCP - run in-process (same safety guards, every call logged):

{"name": "Lounge chair", "units": "in", "expected_size": [26, 31.75, 28],
 "steps": [
   {"tool": "cushion_loft", "name": "SEAT CUSHION", "corners": [[y, z, r], ...], "ref_face": [[..], [..]],
    "width": 24},
   {"tool": "profile_body", "name": "END FRAME R", "plane": "right", "corners": [...], "thickness": 1,
    "start": 12, "edge_round": 0.5, "round_faces": "end", "mirror_name": "END FRAME L"},
   {"tool": "add_rod", "name": "FRONT LEG R", "start": [x, y, z], "end": [x, y, z], "diameter": 1,
    "mirror_name": "FRONT LEG L"},
   {"tool": "add_panels", "panels": [...]},
   {"tool": "add_round", "body": "SIDE RAIL R", "radius_mm": 2.54, "parallel_to": "y", "dry_run": false}]}

"units" is added to every step whose tool takes units (unless the step sets its own). `document` is filled in.
SERVER venv:
  build_piece.py <work>/<spec>.json                  -> new scratch part
  build_piece.py <work>/<spec>.json --doc <part> --only "SEAT CUSHION,END FRAME R"
        -> rebuild just those steps in an open part: the old bodies of each step are deleted first, then the step
           runs again (one part per drawing; corrections never need a new file). Delete-first because delete_body
           tells bodies apart by size + position and refuses identical twins."""
from __future__ import annotations

import argparse
import inspect
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sofa_kit as k  # noqa: E402  (call / run / new_part / finish; imports the server)
from solid_edge_mcp import server  # noqa: E402

def _takes_units(tool: str) -> bool:
    fn = getattr(server, tool, None)
    return fn is not None and "units" in inspect.signature(fn).parameters


def _names(step: dict) -> list[str]:
    out = [step[key] for key in ("name", "mirror_name", "new_name") if step.get(key)]
    out += [p["name"] for p in step.get("panels", []) if p.get("name")]
    return out


async def build(spec: dict, doc: str | None, only: set[str] | None) -> dict:
    doc = doc or await k.new_part(spec["name"])
    log: dict = {"document": doc, "steps": []}
    existing = set(await k.volumes(doc))
    swap: list[str] = []
    for step in spec["steps"]:
        names = _names(step) or ([step["body"]] if step.get("body") else [])
        if only is not None and not (set(names) & only):
            continue
        s = json.loads(json.dumps(step))
        if only is not None:
            for n in [n for n in _names(step) if n in existing]:
                await k.call("delete_body", document=doc, body=n, dry_run=False)
                swap.append(n)
        tool = s.pop("tool")
        args = {"document": doc, **s}
        if "units" not in args and spec.get("units") and _takes_units(tool):
            args["units"] = spec["units"]
        r = await k.call(tool, **args)
        log["steps"].append({"tool": tool, "bodies": names,
                             "result": {kk: r.get(kk) for kk in ("volume_mm3", "rounds", "round_errors", "edge_count",
                                                                 "mirror", "sections", "check")
                                        if isinstance(r, dict) and kk in r} if isinstance(r, dict) else str(r)[:200]})
    log["rebuilt"] = swap
    log["finish"] = (await k.finish(doc, spec.get("expected_size")))["check"]["envelope"]
    return log


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec")
    ap.add_argument("--doc")
    ap.add_argument("--only", help="comma list of body names to (re)build")
    a = ap.parse_args()
    sp = json.loads(Path(a.spec).read_text(encoding="utf-8-sig"))
    k.run(lambda: build(sp, a.doc, set(x.strip() for x in a.only.split(",")) if a.only else None))
