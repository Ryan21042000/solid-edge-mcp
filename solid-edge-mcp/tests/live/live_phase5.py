"""Phase 5 live test: synchronous multi-body modeling through the real tool path.
Builds a small cabinet; every step is checked against hand-calculated volumes.
Writes ONLY new files under C:\\SE_MCP_Scratch. Usage: .venv\\Scripts\\python.exe tests\\live\\live_phase5.py"""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
results: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))


async def call(_tool: str, **a):
    r = await server.mcp.call_tool(_tool, a)
    txt = r.content[-1].text if r.content[-1].type == "text" else r.content[0].text
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return txt


async def expect_error(_label: str, _tool: str, **a) -> None:
    try:
        await call(_tool, **a)
        check(_label, False, "NOT refused")
    except ToolError as e:
        check(_label, True, str(e)[:140])


def near(a: float, b: float, tol: float = 0.5) -> bool:
    return abs(a - b) <= tol


async def main() -> None:
    s = await call("get_session_info")
    for d in s["documents"]:
        if d["in_scratch_folder"]:
            await call("close_scratch", document=d["full_path"])

    doc = (await call("new_part", template=Company, name="mb_cabinet"))["document"]
    info = await call("get_active_document", document=doc)
    check("new part is synchronous", info.get("modeling_mode") == "synchronous", str(info.get("modeling_mode")))

    # panels
    for name, args, vol in (
        ("SIDE PANEL L", dict(x_mm=0, y_mm=0, z_mm=0, width_mm=18, depth_mm=450, height_mm=700), 18 * 450 * 700),
        ("SIDE PANEL R", dict(x_mm=582, y_mm=0, z_mm=0, width_mm=18, depth_mm=450, height_mm=700), 18 * 450 * 700),
        ("TOP", dict(x_mm=0, y_mm=0, z_mm=700, width_mm=600, depth_mm=450, height_mm=18), 600 * 450 * 18),
    ):
        await call("add_body", document=doc, name=name)
        r = await call("add_panel", document=doc, **args)
        check(f"add_panel {name}", r["placement_check"] == "ok" and near(r["body"]["volume_mm3"], vol),
              f"vol {r['body']['volume_mm3']} (exp {vol}), min {r['body']['bbox_min_mm']}, "
              f"unchanged {r['changes']['unchanged']}")

    # guard rails
    await call("add_body", document=doc, name="SHELF")
    await expect_error("refuse 2nd add_body while SHELF pending", "add_body", document=doc, name="X")

    # shaped body via sketch + extrude
    p = (await call("sketch_rectangle", document=doc, plane="top", offset_mm=300, x_mm=18, y_mm=0,
                    width_mm=564, height_mm=430))["profile_id"]
    r = await call("extrude", document=doc, profile_id=p, distance_mm=18, mode="add")
    check("SHELF from sketch+extrude", r.get("new_body") == "SHELF" and near(r["changes"]["created"].get("SHELF", 0),
          564 * 430 * 18), json.dumps(r["changes"]))
    await expect_error("refuse duplicate body name TOP", "add_body", document=doc, name="TOP")
    p = (await call("sketch_rectangle", document=doc, plane="top", x_mm=100, y_mm=100, width_mm=10,
                    height_mm=10))["profile_id"]
    await expect_error("refuse extrude add with no target body", "extrude", document=doc, profile_id=p,
                       distance_mm=5, mode="add")

    # targeted cuts
    p = (await call("sketch_rectangle", document=doc, plane="right", offset_mm=18, x_mm=444, y_mm=0,
                    width_mm=6, height_mm=700))["profile_id"]
    r = await call("extrude", document=doc, profile_id=p, distance_mm=9, direction="reverse", mode="cut",
                   cut_bodies=["SIDE PANEL L"])
    ch = r["changes"]["volume_change_mm3"]
    check("rabbet 6x9x700 only in SIDE PANEL L", list(ch) == ["SIDE PANEL L"] and near(ch["SIDE PANEL L"], -37800),
          json.dumps(ch))
    p = (await call("sketch_circle", document=doc, plane="top", offset_mm=718, cx_mm=300, cy_mm=225,
                    diameter_mm=35))["profile_id"]
    r = await call("extrude", document=doc, profile_id=p, through_all=True, direction="reverse", mode="cut",
                   cut_bodies=["TOP"])
    ch = r["changes"]["volume_change_mm3"]
    exp = -math.pi * 17.5 ** 2 * 18
    check("hole d35 through TOP only (SHELF below untouched)", list(ch) == ["TOP"] and near(ch["TOP"], exp, 0.05)
          and "SHELF" in r["changes"]["unchanged"], f"{json.dumps(ch)} exp {exp:.2f}")

    # rounded-corner stone top
    await call("add_body", document=doc, name="STONE TOP")
    p_info = await call("sketch_rectangle", document=doc, plane="top", offset_mm=718, x_mm=-10, y_mm=-10,
                        width_mm=620, height_mm=470, corner_radius_mm=50)
    r = await call("extrude", document=doc, profile_id=p_info["profile_id"], distance_mm=20, mode="add")
    exp = p_info["expected_area_mm2"] * 20
    got = r["changes"]["created"].get("STONE TOP", 0)
    check("STONE TOP R50 corners volume", near(got, exp, 1.0), f"{got} exp {exp:.2f}")

    # add to an existing body
    p = (await call("sketch_rectangle", document=doc, plane="front", x_mm=0, y_mm=100, width_mm=18,
                    height_mm=50))["profile_id"]
    r = await call("extrude", document=doc, profile_id=p, distance_mm=50, mode="add", body="SIDE PANEL L")
    ch = r["changes"]["volume_change_mm3"]
    check("add 18x50x50 block to SIDE PANEL L", list(ch) == ["SIDE PANEL L"] and near(ch["SIDE PANEL L"], 45000),
          json.dumps(ch))

    # round on TOP's two top edges along X
    box = dict(within_bbox_min_mm=[-1, -1, 717.9], within_bbox_max_mm=[601, 451, 718.1])
    dry = await call("add_round", document=doc, body="TOP", radius_mm=3, parallel_to="x", **box)
    check("round dry run: 2 edges", dry["edge_count"] == 2, f"{dry['edge_count']}")
    r = await call("add_round", document=doc, body="TOP", radius_mm=3, parallel_to="x", dry_run=False, **box)
    ch = r["changes"]["volume_change_mm3"]
    exp = -2 * (9 - math.pi * 9 / 4) * 600
    check("round r3 removes 2317.70 from TOP only", list(ch) == ["TOP"] and near(ch["TOP"], exp, 0.05),
          f"{json.dumps(ch)} exp {exp:.2f}")

    r = await call("rename_body", document=doc, old_name="SHELF", new_name="FIXED SHELF")
    check("rename SHELF -> FIXED SHELF", r["renamed"].get("SHELF") == "FIXED SHELF", json.dumps(r["renamed"]))

    lb = await call("list_bodies", document=doc)
    names = [b["name"] for b in lb["design_bodies"]]
    check("list_bodies shows 5 bodies", sorted(names) == sorted(["SIDE PANEL L", "SIDE PANEL R", "TOP",
                                                                  "FIXED SHELF", "STONE TOP"]), ", ".join(names))

    cap = await call("capture_view", document=doc, view="iso")
    print("capture:", cap)
    step = await call("export", document=doc, format="step")
    check("STEP export", step["bytes"] > 1000, step["path"])
    sv = await call("save_scratch", document=doc)
    check("save_scratch", sv["dirty"] is False, sv["document"])


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    except Exception as e:  # noqa: BLE001
        results.append(("test run completed", False, f"{type(e).__name__}: {e}"))
    finally:
        server.worker.stop()
        print("\n=== RESULTS")
        for label, ok, detail in results:
            print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""))
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
