"""Live test of build_steps (one call runs a whole build) on a NEW scratch part (offline).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_build_steps.py"""
from __future__ import annotations

import asyncio
import json
import time

from solid_edge_mcp import server

TEMPLATE = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"  # any local part template works
results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                return c.text
    return None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


# A 30 x 16 x 20 in box: sides, top, bottom, back as panels, one extra body by add_body + add_panel,
# a mirrored copy, an edge round and an in-place edit.
PANELS = [
    {"name": "SIDE L", "x": -15, "y": -8, "z": 0, "width": 0.75, "depth": 16, "height": 19.25},
    {"name": "TOP", "x": -15, "y": -8, "z": 19.25, "width": 30, "depth": 16, "height": 0.75},
    {"name": "BOTTOM", "x": -14.25, "y": -8, "z": 0, "width": 28.5, "depth": 15.5, "height": 0.75},
    {"name": "BACK", "x": -14.25, "y": 7.5, "z": 0, "width": 28.5, "depth": 0.5, "height": 19.25},
]
STEPS = [
    {"tool": "add_panels", "panels": PANELS, "label": "case panels"},
    {"tool": "mirror_body", "body": "SIDE L", "new_name": "SIDE R", "plane": "right", "at": 0},
    {"tool": "add_body", "name": "SHELF"},
    {"tool": "add_panel", "x_mm": -14.25 * 25.4, "y_mm": -7.5 * 25.4, "z_mm": 9 * 25.4,
     "width_mm": 28.5 * 25.4, "depth_mm": 15 * 25.4, "height_mm": 0.75 * 25.4},
    {"tool": "add_round", "body": "TOP", "radius_mm": 3, "parallel_to": "x", "dry_run": False},
    {"tool": "edit_body", "body": "SHELF", "move": [0, 0, 1]},
]


async def main() -> None:
    doc = (await call("new_part", template=TEMPLATE, name="build_steps_test"))["document"]

    v = await call("build_steps", document=doc, steps=STEPS + [{"tool": "add_body", "nmae": "X"}], units="in")
    check("bad step -> nothing runs", v["ran"] == 0 and any("nmae" in p for p in v["problems"]), str(v["problems"]))
    v = await call("build_steps", document=doc, steps=STEPS, units="in", validate_only=True)
    check("validate_only plan", v["valid"] and len(v["plan"]) == len(STEPS), json.dumps(v["plan"]))

    t0 = time.time()
    r = await call("build_steps", document=doc, steps=STEPS, units="in", expected_size=[30, 16, 20])
    wall = time.time() - t0
    check("whole build in one call", r["ran"] == len(STEPS) and not r["failed"],
          f"{wall:.1f} s wall, {r['elapsed_s']} s reported; per step " +
          ", ".join(f"{s['n']}:{s['elapsed_s']}" for s in r["steps"]))
    if r["failed"]:
        print(json.dumps(r["steps"], indent=1))
    env = r["check"]["envelope"]
    check("check_design at the end: 30 x 16 x 20, no overlaps",
          env.get("size_check") == "ok" and not r["check"]["overlaps"], json.dumps([env.get("size"), r["check"]["overlaps"]]))
    shelf = next(s for s in r["steps"] if s["tool"] == "edit_body")
    check("edit_body step result summarised", shelf["result"].get("check") == "ok", json.dumps(shelf["result"]))

    bodies = {b["name"]: b for b in (await call("list_bodies", document=doc))["design_bodies"]}
    check("6 named bodies", set(bodies) == {"SIDE L", "SIDE R", "TOP", "BOTTOM", "BACK", "SHELF"}, str(sorted(bodies)))

    # stop on error: second step names a body that doesn't exist
    e = await call("build_steps", document=doc, check=False, units="in",
                   steps=[{"tool": "edit_body", "body": "SHELF", "move": [0, 0, -1]},
                          {"tool": "edit_body", "body": "NOPE", "move": [1, 0, 0]},
                          {"tool": "edit_body", "body": "SHELF", "move": [0, 0, 1]}])
    check("stops at the failing step, reports the rest", e["ran"] == 2 and e["stopped_at"] == 2
          and len(e["not_run"]) == 1 and "No design body" in e["steps"][1]["error"], e["steps"][1].get("error", "")[:90])

    # rebuild one panel of a multi-panel step + the mirrored side
    o = await call("build_steps", document=doc, steps=STEPS, units="in", only=["BACK", "SIDE R"],
                   expected_size=[30, 16, 20])
    after = {b["name"] for b in (await call("list_bodies", document=doc))["design_bodies"]}
    check("only=[BACK, SIDE R]: deleted + rebuilt, nothing duplicated",
          sorted(o.get("rebuilt", [])) == ["BACK", "SIDE R"] and not o["failed"] and after == set(bodies)
          and not o["check"]["overlaps"], f"rebuilt {o.get('rebuilt')}, ran {o['ran']}, bodies {len(after)}")
    await call("save_scratch", document=doc)
    await call("close_scratch", document=doc)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    except Exception as ex:  # noqa: BLE001
        results.append(("test run completed", False, f"{type(ex).__name__}: {ex}"))
    finally:
        server.worker.stop()
        print("\n=== RESULTS")
        for label, ok, detail in results:
            if not ok:
                print(f"FAIL  {label}  | {detail}")
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
