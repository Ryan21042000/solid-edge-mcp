"""Live test of add_panels / check_design / edit_body / show_dimensions through the MCP tool path.
Uses the dresser panel list (tests/build_dresser.py, inches) on a NEW scratch part.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_design_tools.py"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
import build_dresser as dr  # noqa: E402  (panel table only)

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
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


def close(a, b, tol=1e-3):
    return all(abs(x - y) < tol for x, y in zip(a, b))


async def main() -> None:
    doc = (await call("new_part", template=Company, name="design_tools_test"))["document"]
    panels = [{"name": n, "x": x, "y": y, "z": z, "width": w, "depth": d, "height": h}
              for n, (x, y, z, w, d, h) in dr.PANELS.items()]
    t0 = time.time()
    r = await call("add_panels", document=doc, panels=panels, units="in")
    dt_s = time.time() - t0
    check(f"add_panels: {len(panels)} panels in one call", r["built"] == len(panels)
          and all(p["check"] == "ok" for p in r["panels"]) and not r["problems"], f"{dt_s:.1f} s")
    check("add_panels: no overlaps, envelope 54 x 23.75 x 36.875",
          not r["overlaps"] and r["envelope"]["size"] == [54.0, 23.75, 36.875], json.dumps(r["envelope"]["size"]))
    check("add_panels: live dimensions hidden", r["dimensions_visible"] is False, "")

    c = await call("check_design", document=doc, units="in", expected_size=[54, 23.75, 36.875],
                   pairs=[["DOOR", "LEFT SIDE"], ["DRAWER 1 FRONT", "DRAWER 2 FRONT"], ["DOOR", "BOTTOM"]])
    g = {tuple(x["pair"]): x["gap_xyz"] for x in c["gaps"]}
    check("check_design: envelope size ok", c["envelope"]["size_check"] == "ok", "")
    check("check_design: door .135 from left side (x)", abs(g[("DOOR", "LEFT SIDE")][0] - 0.135) < 1e-3,
          str(g[("DOOR", "LEFT SIDE")]))
    check("check_design: drawer 1-2 reveal .125 (z)", abs(g[("DRAWER 1 FRONT", "DRAWER 2 FRONT")][2] - 0.125) < 1e-3,
          str(g[("DRAWER 1 FRONT", "DRAWER 2 FRONT")]))

    # edit 1: move the shelf up 3"
    e = await call("edit_body", document=doc, body="SHELF", units="in", move=[0, 0, 3])
    check("edit_body move SHELF +3 z", e["check"] == "ok" and not e["other_bodies_changed"]
          and abs(e["after"]["min"][2] - 24.0) < 1e-3, f"{e['steps']} -> z {e['after']['min'][2]}")
    # edit 2: grow BOTTOM down to 3.5 -> must overlap the kickplate, and check_design must see it
    e = await call("edit_body", document=doc, body="BOTTOM", units="in", new_min=[None, None, 3.5])
    check("edit_body BOTTOM bottom face -> z 3.5 (only that face)", e["check"] == "ok"
          and close(e["after"]["size"], [52.0, 19.5, 1.25]) and not e["other_bodies_changed"], json.dumps(e["after"]))
    c = await call("check_design", document=doc, units="in")
    ov = [(o["a"], o["b"]) for o in c["overlaps"]]
    check("check_design catches BOTTOM/KICKPLATE overlap", any("BOTTOM" in p and "KICKPLATE" in p for p in ov), str(ov))
    e = await call("edit_body", document=doc, body="BOTTOM", units="in", new_min=[None, None, 4.0])
    c = await call("check_design", document=doc, units="in")
    check("edit_body revert BOTTOM -> overlap gone", e["check"] == "ok" and not c["overlaps"], str(c["overlaps"]))
    # edit 3: both sides of one axis + a move in one call
    e = await call("edit_body", document=doc, body="DOOR", units="in", new_min=[1.2, None, None],
                   new_max=[21.7, None, None])
    check("edit_body DOOR x 1.2..21.7 (both sides)", e["check"] == "ok"
          and close(e["after"]["min"][:1] + e["after"]["max"][:1], [1.2, 21.7]), json.dumps(e["steps"]))
    e = await call("edit_body", document=doc, body="DRAWER 3 BOX BOTTOM", units="in", new_max=[None, None, 99],
                   move=[0, 0, 0.5])
    check("edit_body move + resize in one call", e["check"] == "ok" and not e["other_bodies_changed"],
          json.dumps(e["steps"]))
    # error cases
    try:
        await call("edit_body", document=doc, body="DOOR", units="in", new_min=[30, None, None])
        check("edit_body refuses inverted box", False, "not refused")
    except ToolError as ex:
        check("edit_body refuses inverted box", "greater than" in str(ex), str(ex)[:100])
    try:
        await call("edit_body", document=doc, body="NOPE", units="in", move=[1, 0, 0])
        check("edit_body unknown body", False, "not refused")
    except ToolError as ex:
        check("edit_body unknown body -> lists bodies", "No design body" in str(ex), str(ex)[:80])

    v = await call("show_dimensions", document=doc, visible=True)
    v2 = await call("show_dimensions", document=doc, visible=False)
    check("show_dimensions on/off", v["dimensions_visible"] is True and v2["dimensions_visible"] is False, "")
    await call("save_scratch", document=doc)
    s = await call("rotate_view", document=doc, angle_deg=0, start_view="iso")
    print("image:", s and s.get("image_path"))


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
            if not ok:
                print(f"FAIL  {label}  | {detail}")
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
