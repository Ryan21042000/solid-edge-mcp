"""Live test of the shape-builder tools (profile_loft, profile_body via sketch_profile, add_rod) run through
build_steps. SYNTHETIC fixture (simple generic shapes, no product design, no skill needed): a crowned soft-ended
loft between two profile bodies, two rods (one leaning, mirrored). NEW scratch part (offline), checks, then
closes the part. NEVER Recompute.
Run: .venv\\Scripts\\python.exe tests\\live\\live_shape_tools.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from _templates import local_part_template  # noqa: E402

PART_TEMPLATE = local_part_template()
IN = 25.4
# Loft stations (offset in, scale, stretch): a 5 % crown across a 20" width and a soft roll over the last 1" of each
# side down to 0.6 scale. Fixed numbers so the test depends on nothing outside the server.
STATIONS = [[-9.985, 0.5963, 0.9081], [-9.95, 0.656, 0.9236], [-9.88, 0.7256, 0.9417], [-9.75, 0.8053, 0.9624],
            [-9.55, 0.8795, 0.9817], [-9.3, 0.9303, 0.9949], [-9.0, 0.95, 1.0], [-8.5, 0.9554, 1.0],
            [-7.7, 0.9634, 1.0], [-6.42, 0.9746, 1.0], [-4.372, 0.9882, 1.0], [-1.372, 0.9988, 1.0], [0.0, 1.0, 1.0]]
STATIONS += [[-o, s, t] for o, s, t in reversed(STATIONS[:-1])]
STEPS = [
    {"tool": "profile_loft", "name": "LOFT", "plane": "right", "anchor": [[18, 4], [0, 4]],
     "corners": [[0, 4, 1.5], [0, 9, 2.0], [18, 9.5, 2.0], [18, 4, 1.0]],
     "stations": [{"offset": o, "scale": s, "stretch": t} for o, s, t in STATIONS]},
    {"tool": "profile_body", "name": "FRAME R", "mirror_name": "FRAME L", "plane": "right", "start": 10,
     "thickness": 1, "edge_round": 0.4, "round_faces": "end",
     "corners": [[0.5, 3.5, 0.8], [0.5, 7.5, 1.0], [19.5, 7.5, 1.0], [19.5, 3.5, 0.8]]},
    {"tool": "add_rod", "name": "ROD R", "mirror_name": "ROD L", "start": [10.5, 2, 0], "end": [10.5, 2, 3.5],
     "diameter": 1},
    {"tool": "add_rod", "name": "LEAN R", "start": [8, 18, 0], "end": [8, 16.5, 3.5], "diameter": 1},
]
CHECKS: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                return c.text
    return None


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, ok, detail))


async def go() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="shape_tools_test"))["document"]
    log = await call("build_steps", document=doc, steps=STEPS, units="in", expected_size=[22, 20, 10])
    check("build_steps ran all steps", log["ran"] == len(STEPS) and not log["failed"],
          json.dumps([s.get("error") for s in log["steps"] if not s["ok"]]))
    bodies = (await call("list_bodies", document=doc))["design_bodies"]
    vols = {b["name"]: b.get("volume_mm3") for b in bodies}
    boxes = {b["name"]: [[round(v / IN, 2) for v in b["bbox_min_mm"]], [round(v / IN, 2) for v in b["bbox_max_mm"]]]
             for b in bodies}
    check("6 bodies", len(vols) == 6, str(sorted(vols)))
    c = boxes.get("LOFT")
    check("loft width ~20 (sides at +-10)", c is not None and abs(c[1][0] - 10.0) < 0.05, str(c))
    check("loft keeps the profile height (top ~9.4-9.6)", c is not None and 9.2 < c[1][2] < 9.7, str(c))
    check("loft volume > 0", (vols.get("LOFT") or 0) > 1e6, str(vols.get("LOFT")))
    check("frame mirrored to -11..-10", boxes.get("FRAME L", [[0]])[0][0] == -11.0, str(boxes.get("FRAME L")))
    r = log["steps"][1]["result"]
    check("frame outer face rounded", bool(r.get("rounds")) and not r.get("round_errors"), str(r))
    check("leaning rod spans y 16..18.5 (a little more: its diameter is square to it)",
          abs(boxes["LEAN R"][0][1] - 15.96) < 0.02 and abs(boxes["LEAN R"][1][1] - 18.54) < 0.02,
          str(boxes.get("LEAN R")))
    check("rod mirrored", "ROD L" in vols, str(sorted(vols)))
    print("build_steps", log["elapsed_s"], "s:", ", ".join(f"{s['n']}:{s['elapsed_s']}" for s in log["steps"]))
    await call("close_scratch", document=doc, save=False)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(go())
    except Exception as e:  # noqa: BLE001
        CHECKS.append(("test run completed", False, f"{type(e).__name__}: {e}"))
    finally:
        server.worker.stop()
    for n, ok, d in CHECKS:
        print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  ({d})"))
    print(f"{sum(ok for _, ok, _ in CHECKS)}/{len(CHECKS)} passed")
