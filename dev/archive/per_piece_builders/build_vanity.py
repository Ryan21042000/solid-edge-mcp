"""Real-world test 2: 52" Vanity Base - Sink Left (PARTNO rev B, _sketch PDF, 16 sheets).
Synchronous multi-body part built only through the MCP tools; every step volume-checked.
Ignored (user: no holes): dowel/pocket/screw holes, faucet hole, levelers, clips, frame tabs/gussets.
Included: sink cutout in the quartz (17 x 12.625, R.750). Frame modeled as SOLID 1.5" square bars.

Axes: X = width (left->right from the front), Y = depth (front->back), Z = up.
Origin: front-left corner of the quartz top, at the floor. Inches in the table; tools take mm.
Positions come from the dowel/clip hole tables on the side, mid and panel sheets.
Usage: .venv\\Scripts\\python.exe tests\\build_vanity.py"""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
IN = 25.4
IN3 = IN ** 3

CAB_Z = 11.750   # floor -> underside of cabinet (top of frame)
SIDE_Y = 0.500   # quartz overhangs the cabinet 0.5 at the front, flush at the back
PANEL_Y = SIDE_Y + 0.079  # bottom / mid / subtop: 22.421 deep, flush at the back of the 22.5 sides
FACE_Y = SIDE_Y + 0.157   # front panel and shelf set back .157 (side A1/A2 at .532; right side A6/A9)

# name: (x, y, z, width X, depth Y, height Z) inches
PANELS = {
    "SIDE-PANEL-LEFT":        (0.500, SIDE_Y, CAB_Z, 1.000, 22.500, 21.250),
    "SIDE-PANEL-RIGHT":       (50.500, SIDE_Y, CAB_Z, 1.000, 22.500, 21.250),
    "BOTTOM PANEL":           (1.500, PANEL_Y, CAB_Z, 49.000, 22.421, 1.058),
    "MID-PANEL":              (31.500, PANEL_Y, CAB_Z + 1.058, 1.000, 22.421, 20.192),
    "SUBTOP":                 (32.500, PANEL_Y, CAB_Z + 20.500, 18.000, 22.421, 0.750),
    "SHELF-PANEL":            (32.500, FACE_Y, CAB_Z + 11.250, 18.000, 21.593, 0.808),
    "BACK PANEL":             (32.500, 22.250, CAB_Z + 1.058, 18.000, 0.750, 19.442),
    "FRONT PANEL":            (1.500, FACE_Y, CAB_Z + 11.250, 30.000, 0.750, 10.000),
    "BACK PANEL 2":           (1.500, 22.250, CAB_Z + 15.250, 30.000, 0.750, 6.000),
    "REMOVABLE PANEL":        (1.5195, SIDE_Y + 9.000, CAB_Z + 1.058, 29.961, 0.750, 11.750),
    "QUARTZ TOP @ LH VANITY": (0.000, 0.000, CAB_Z + 21.250, 52.000, 23.000, 0.787),
    "BACK SPLASH VANITY":     (0.000, 22.213, CAB_Z + 22.037, 52.000, 0.787, 2.000),
}
FRAME = "FRAME - 52 VANITY BASE HOME 2"
T = 1.5                 # tube size
FX0, FY0 = 1.0, 1.0     # frame 50 x 21.5, inset 0.5 from the cabinet sides
FW, FD, FH = 50.0, 21.5, 11.474  # FH includes leveler height per sheet 16; legs stop at the floor gap
FRAME_BOTTOM = CAB_Z - FH

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                pass
    return None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def add_bar(doc: str, x: float, y: float, z: float, w: float, d: float, h: float) -> float:
    """Add a box to the FRAME body (sketch on an offset top plane + extrude into the body). Returns change."""
    p = await call("sketch_rectangle", document=doc, plane="top", offset_mm=z * IN, x_mm=x * IN, y_mm=y * IN,
                   width_mm=w * IN, height_mm=d * IN)
    r = await call("extrude", document=doc, profile_id=p["profile_id"], distance_mm=h * IN, direction="normal",
                   mode="add", body=FRAME)
    return r["changes"]["volume_change_mm3"].get(FRAME, 0.0)


async def main() -> None:
    doc = (await call("new_part", template=Company, name="PARTNO_Vanity_Base_Sink_Left"))["document"]
    print("document:", doc, flush=True)

    for name, (x, y, z, w, d, h) in PANELS.items():
        await call("add_body", document=doc, name=name)
        r = await call("add_panel", document=doc, x_mm=x * IN, y_mm=y * IN, z_mm=z * IN,
                       width_mm=w * IN, depth_mm=d * IN, height_mm=h * IN)
        exp = w * d * h * IN3
        got = r["changes"]["created"].get(name, 0)
        check(f"{name} {w} x {d} x {h}", r["placement_check"] == "ok" and abs(got - exp) < 1
              and not r["changes"].get("volume_change_mm3"), f"vol {got:,.1f} (exp {exp:,.1f})")

    # sink cutout: quartz sheet 14 -> 8.125 from left, 4.625 from front, 17 x 12.625, R.750
    p = await call("sketch_rectangle", document=doc, plane="top", offset_mm=(CAB_Z + 21.25) * IN,
                   x_mm=8.125 * IN, y_mm=4.625 * IN, width_mm=17.0 * IN, height_mm=12.625 * IN,
                   corner_radius_mm=0.75 * IN)
    r = await call("extrude", document=doc, profile_id=p["profile_id"], direction="normal", mode="cut",
                   through_all=True, cut_bodies=["QUARTZ TOP @ LH VANITY"])
    exp = -(17.0 * 12.625 - (4 - math.pi) * 0.75 ** 2) * 0.787 * IN3
    ch = r["changes"]["volume_change_mm3"]
    check("sink cutout cuts only the quartz", set(ch) == {"QUARTZ TOP @ LH VANITY"}
          and abs(ch["QUARTZ TOP @ LH VANITY"] - exp) < 1, f"{ch} (exp {exp:,.1f})")

    # frame: top rails (front, back, left, right) + 4 legs, all in one body
    rz = CAB_Z - T
    await call("add_body", document=doc, name=FRAME)
    r = await call("add_panel", document=doc, x_mm=FX0 * IN, y_mm=FY0 * IN, z_mm=rz * IN,
                   width_mm=FW * IN, depth_mm=T * IN, height_mm=T * IN)
    total = r["changes"]["created"].get(FRAME, 0.0)
    total += await add_bar(doc, FX0, FY0 + FD - T, rz, FW, T, T)
    total += await add_bar(doc, FX0, FY0 + T, rz, T, FD - 2 * T, T)
    total += await add_bar(doc, FX0 + FW - T, FY0 + T, rz, T, FD - 2 * T, T)
    leg_h = FH - T
    for lx in (FX0, FX0 + FW - T):
        for ly in (FY0, FY0 + FD - T):
            total += await add_bar(doc, lx, ly, FRAME_BOTTOM, T, T, leg_h)
    exp = (2 * FW * T * T + 2 * (FD - 2 * T) * T * T + 4 * T * T * leg_h) * IN3
    check("frame (solid 1.5 bars) volume", abs(total - exp) < 2, f"{total:,.1f} (exp {exp:,.1f})")

    b = await call("list_bodies", document=doc)
    lo = [min(x["bbox_min_mm"][i] for x in b["design_bodies"]) for i in range(3)]
    hi = [max(x["bbox_max_mm"][i] for x in b["design_bodies"]) for i in range(3)]
    size_in = [round((h - l) / IN, 3) for l, h in zip(lo, hi)]
    check("overall 52 W x 23 D, 35.787 to top of splash", size_in[:2] == [52.0, 23.0]
          and abs(hi[2] / IN - 35.787) < 1e-3, f"size {size_in}, top {hi[2] / IN:.3f}")
    check("13 design bodies", len(b["design_bodies"]) == 13, str([x["name"] for x in b["design_bodies"]]))

    boxes = {x["name"]: (x["bbox_min_mm"], x["bbox_max_mm"]) for x in b["design_bodies"]}
    clashes = []
    names = list(boxes)
    for i, a in enumerate(names):
        for c in names[i + 1:]:
            ov = [min(boxes[a][1][k], boxes[c][1][k]) - max(boxes[a][0][k], boxes[c][0][k]) for k in range(3)]
            if all(o > 0.01 for o in ov):
                clashes.append((a, c, [round(o / IN, 3) for o in ov]))
    check("no overlapping bodies (bounding boxes)", not clashes, str(clashes))

    await call("save_scratch", document=doc)
    s1 = await call("rotate_view", document=doc, angle_deg=0, start_view="iso", fit=True)
    s2 = await call("rotate_view", document=doc, angle_deg=180, axis="z", start_view="iso", fit=True)
    print("images:", s1 and s1.get("image_path"), s2 and s2.get("image_path"))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    except Exception as e:  # noqa: BLE001
        results.append(("build completed", False, f"{type(e).__name__}: {e}"))
    finally:
        server.worker.stop()
        print("\n=== RESULTS")
        for label, ok, detail in results:
            print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""))
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
