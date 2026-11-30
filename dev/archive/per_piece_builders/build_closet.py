"""Real-world test 4: Closet, Panel Right (PARTNO rev B, sheet 1 only: concept).
Construction proposed by Claude, approved by the user ("go") 2026-11-23. All sizes are parameters.
Axes: X from the trim (left) end, Y from the front, Z from the floor. Inches here; tools take mm.
Usage: .venv\\Scripts\\python.exe tests\\build_closet.py"""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
IN = 25.4

# ---- parameters ---------------------------------------------------------------
W, D, H = 48.0, 23.75, 75.0          # W = trim-to-fit length (typ 45 on site)
END_T = 1.0                          # right end panel (full height) and left end panel (box height)
BOX_H = 6.75                         # top box height (Detail E); the box is OPEN underneath (no bottom)
TOP_T = 1.0
RAIL_T = 0.75                        # back (wall) rail under the top; NO fascia/apron at the front (user)
ROD_D, ROD_FROM_BACK, ROD_BELOW_BOX = 1.25, 12.0, 2.0
NOTCH_BELOW_BOX, NOTCH_H, NOTCH_DEPTH = 1.0, 2.0, 1.0   # cord notch in the end panel's back edge

# ---- derived ------------------------------------------------------------------
BW = W - 2 * END_T                   # box parts between the two end panels = 46
BOX_Z = H - BOX_H                    # underside of the box = 68.25
INNER_H = BOX_H - TOP_T              # fascia / rail height under the top = 5.75
PANELS = {
    "END PANEL RIGHT": (W - END_T, 0, 0, END_T, D, H),
    "END PANEL LEFT":  (0, 0, BOX_Z, END_T, D, BOX_H),
    "TOP":             (END_T, 0, H - TOP_T, BW, D, TOP_T),
    "BACK RAIL":       (END_T, D - RAIL_T, BOX_Z, BW, RAIL_T, INNER_H),
}
ROD_Y, ROD_Z = D - ROD_FROM_BACK, BOX_Z - ROD_BELOW_BOX
NOTCH_Z1 = BOX_Z - NOTCH_BELOW_BOX
NOTCH_Z0 = NOTCH_Z1 - NOTCH_H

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


async def main() -> None:
    doc = (await call("new_part", template=Company, name="PARTNO_Closet_Panel_Right"))["document"]
    print("document:", doc, flush=True)
    for name, (x, y, z, w, d, h) in PANELS.items():
        await call("add_body", document=doc, name=name)
        r = await call("add_panel", document=doc, x_mm=x * IN, y_mm=y * IN, z_mm=z * IN,
                       width_mm=w * IN, depth_mm=d * IN, height_mm=h * IN)
        exp = w * d * h * IN ** 3
        got = r["changes"]["created"].get(name, 0)
        check(f"{name} {w:.3f} x {d:.3f} x {h:.3f}", r["placement_check"] == "ok" and abs(got - exp) < 1
              and not r["changes"].get("volume_change_mm3"), f"vol {got:,.1f}")

    # clothes rod: circle on the RIGHT plane (sketch x -> +Y, y -> +Z, normal +X), extruded +X the box length
    await call("add_body", document=doc, name="CLOTHES ROD")
    p = await call("sketch_circle", document=doc, plane="right", offset_mm=END_T * IN, cx_mm=ROD_Y * IN,
                   cy_mm=ROD_Z * IN, diameter_mm=ROD_D * IN)
    r = await call("extrude", document=doc, profile_id=p["profile_id"], distance_mm=BW * IN, direction="normal",
                   mode="add")
    exp = math.pi * (ROD_D / 2) ** 2 * BW * IN ** 3
    got = r["changes"]["created"].get("CLOTHES ROD", 0)
    check(f"CLOTHES ROD dia {ROD_D} x {BW}", abs(got - exp) < 1 and not r["changes"].get("volume_change_mm3"),
          f"vol {got:,.1f} (exp {exp:,.1f})")

    # cord notch in the end panel's back edge (Detail E), cut only the end panel
    p = await call("sketch_rectangle", document=doc, plane="right", x_mm=(D - NOTCH_DEPTH) * IN,
                   y_mm=NOTCH_Z0 * IN, width_mm=NOTCH_DEPTH * IN, height_mm=NOTCH_H * IN)
    r = await call("extrude", document=doc, profile_id=p["profile_id"], direction="normal", mode="cut",
                   through_all=True, cut_bodies=["END PANEL RIGHT"])
    ch = r["changes"]["volume_change_mm3"]
    exp = -NOTCH_DEPTH * NOTCH_H * END_T * IN ** 3
    check("cord notch 1 x 2 cuts only the end panel", set(ch) == {"END PANEL RIGHT"}
          and abs(ch["END PANEL RIGHT"] - exp) < 1, f"{ch} (exp {exp:,.1f})")

    b = await call("list_bodies", document=doc)
    bodies = b["design_bodies"]
    lo = [min(x["bbox_min_mm"][i] for x in bodies) for i in range(3)]
    hi = [max(x["bbox_max_mm"][i] for x in bodies) for i in range(3)]
    size_in = [round((h - l) / IN, 3) for l, h in zip(lo, hi)]
    check("overall 48 x 23.75 x 75", size_in == [W, D, H], str(size_in))
    check("5 design bodies (no bottom, no fascia)", len(bodies) == 5, str([x["name"] for x in bodies]))

    boxes = {x["name"]: (x["bbox_min_mm"], x["bbox_max_mm"]) for x in bodies}
    names = list(boxes)
    clashes = []
    for i, a in enumerate(names):
        for c in names[i + 1:]:
            ov = [min(boxes[a][1][k], boxes[c][1][k]) - max(boxes[a][0][k], boxes[c][0][k]) for k in range(3)]
            if all(o > 0.01 for o in ov):
                clashes.append((a, c, [round(o / IN, 3) for o in ov]))
    check("no overlapping bodies", not clashes, str(clashes))
    rod = boxes["CLOTHES ROD"]
    rod_in = [round(v / IN, 3) for v in rod[0] + rod[1]]
    check("open underneath and at the front (no BOTTOM, no FASCIA)",
          "BOTTOM" not in boxes and "FASCIA" not in boxes, "")
    check("rod: 12 from back, 2 below the box, between the end panels",
          rod_in == [END_T, ROD_Y - ROD_D / 2, ROD_Z - ROD_D / 2, W - END_T, ROD_Y + ROD_D / 2, ROD_Z + ROD_D / 2],
          str(rod_in))

    await call("save_scratch", document=doc)
    s1 = await call("rotate_view", document=doc, angle_deg=0, start_view="iso", fit=True)
    s2 = await call("rotate_view", document=doc, angle_deg=150, axis="z", start_view="iso", fit=True)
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
            if not ok:
                print(f"FAIL  {label}  | {detail}")
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
