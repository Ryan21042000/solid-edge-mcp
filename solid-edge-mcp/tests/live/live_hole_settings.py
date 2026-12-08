"""Live test of the hole settings profile: list_hole_settings, add_hole_feature(setting=...), save_hole_setting.
Runs against a COPY of hole_settings.json (env SE_MCP_HOLE_SETTINGS), so the real profile is not changed.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_hole_settings.py"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from solid_edge_mcp.core.paths import DATA_DIR  # noqa: E402  (no server import yet)

REAL = Path(os.environ.get("SE_MCP_HOLE_SETTINGS", DATA_DIR / "hole_settings.json"))
TMP = Path(tempfile.mkdtemp(prefix="hole_settings_test_")) / "hole_settings.json"
shutil.copy(REAL, TMP)
os.environ["SE_MCP_HOLE_SETTINGS"] = str(TMP)

from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from _templates import local_part_template  # noqa: E402

PART_TEMPLATE = local_part_template()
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


async def refused(label: str, tool: str, **args) -> None:
    try:
        r = await call(tool, **args)
        check(label, False, f"not refused: {str(r)[:150]}")
    except ToolError as e:
        check(label, True, str(e)[:160])


async def use(doc, label, setting, body, face, positions, expect: dict, **extra):
    r = await call("add_hole_feature", document=doc, body=body, face=face, positions=positions, setting=setting,
                   **extra)
    got = {k: r.get(k) for k in expect}
    check(label, r["check"] == "ok" and got == expect and r["setting"] == setting,
          f"{got} removed {r['removed_mm3']} / calc {r['expected_mm3']}" + (f" | {r.get('setting_note')}"
                                                                          if r.get("setting_note") else ""))


async def main() -> None:
    lst = await call("list_hole_settings")
    check("profile lists the 56 imported presets", lst["count"] == 56, lst["file"])
    f = await call("list_hole_settings", filter_text="mini-fix")
    check("filter 'mini-fix'", f["count"] >= 5, str([s["name"] for s in f["settings"]])[:150])

    doc = (await call("new_part", template=PART_TEMPLATE, name="hole_settings_test"))["document"]
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "LEFT SIDE", "x": -12, "y": 0, "z": 0, "width": 0.75, "depth": 16, "height": 28.25},
        {"name": "TOP", "x": -12, "y": 0, "z": 28.25, "width": 24, "depth": 16, "height": 0.75},
        {"name": "BACK", "x": -11.25, "y": 15.25, "z": 0, "width": 22.5, "depth": 0.75, "height": 28.25},
    ])
    await use(doc, "2A_5 x 15 ADJ SHLF BORING: 5 holes, LEFT SIDE inside", "2A_5 x 15 ADJ SHLF BORING", "LEFT SIDE",
              "inside", [[37, z] for z in (200, 232, 264, 296, 328)],
              {"hole_type": "simple", "diameter": 5.0, "depth": 15.0, "holes": 5})
    await use(doc, "MINI-FIX-CAM 15 x 15 from below the TOP", "MINI-FIX-CAM", "TOP", "bottom", [[-250, 100]],
              {"hole_type": "simple", "diameter": 15.0, "depth": 15.0})
    await use(doc, "inch counterbore preset (3/16 THRU WITH 3/8 CBR)", "3/16 THRU WITH 3/8 CBR", "TOP", "top",
              [[0, 300]], {"hole_type": "counterbore", "diameter": 4.7625, "depth": "through",
                           "counterbore_diameter": 9.525, "counterbore_depth": 4.7625})
    await use(doc, "flush countersink preset (FB Screw #8FH)", "FB Screw_ThruHole_#8FH 5mmDIA THRU - flush CntrSink",
              "BACK", "back", [[-200, 600], [200, 600]],
              {"hole_type": "countersink", "diameter": 5.0, "depth": "through", "countersink_diameter": 8.0,
               "countersink_angle_deg": 82.0})
    await use(doc, "118 deg drill point preset (5MM X 12.7MM DEEP)", "5MM X 12.7MM DEEP", "BACK", "front",
              [[0, 300]], {"hole_type": "simple", "diameter": 5.0, "depth": 12.7, "bottom_angle_deg": 118.0})
    await use(doc, "Through Next preset cut as through (2B_MINI-FIX BOLT 8.2 x 34)", "2B_MINI-FIX BOLT 8.2 x 34",
              "TOP", "top", [[250, 100]], {"hole_type": "simple", "diameter": 8.2, "depth": "through"})
    await use(doc, "preset with depth override (8 X 15 -> 10 deep)", "8 X 15", "TOP", "top", [[100, 200]],
              {"hole_type": "simple", "diameter": 8.0, "depth": 10.0}, depth=10)

    s = await call("save_hole_setting", name="CLAUDE TEST 6 X 10", hole_type="simple", diameter=6, depth=10)
    check("save_hole_setting adds a preset", s["saved"]["name"] == "CLAUDE TEST 6 X 10")
    await use(doc, "use the new preset", "CLAUDE TEST 6 X 10", "TOP", "top", [[-100, 200]],
              {"hole_type": "simple", "diameter": 6.0, "depth": 10.0})
    await refused("refuses saving a duplicate name", "save_hole_setting", name="CLAUDE TEST 6 X 10",
                  hole_type="simple", diameter=6, depth=12)
    await refused("refuses the unsupported counterdrill preset", "add_hole_feature", document=doc, body="TOP",
                  face="top", positions=[[0, 100]], setting="WOODSCREW_CBORE")
    await refused("unknown preset name suggests similar ones", "add_hole_feature", document=doc, body="TOP",
                  face="top", positions=[[0, 100]], setting="mini-fix")
    check("real profile untouched", "CLAUDE TEST" not in REAL.read_text(encoding="utf-8"))

    await call("save_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part: {doc}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
