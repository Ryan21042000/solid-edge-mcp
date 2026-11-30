"""Real-world test 3: Dresser Base w/ 1 Door, 3 Drawers (PARTNO rev B, sheet 1 only: overall dims).
Construction PROPOSED by Claude and approved by the user 2026-11-23; every size below is a parameter.
Axes: X = width from the left, Y = depth from the front, Z = up from the floor. Inches here; tools take mm.
Usage: .venv\\Scripts\\python.exe tests\\build_dresser.py"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
IN = 25.4

# ---- parameters (edit and rerun) ------------------------------------------------
W, D, H = 54.0, 23.75, 36.875          # overall (stone top not modeled)
SIDE_T = 1.0                           # sides, full height / depth
BACK_T, BACK_INSET = 0.75, 2.75        # back panel set in from the back of the sides
KICK_H = 4.0                           # toe kick height = UNDERSIDE of the bottom panel (Section A-A "4")
BOTTOM_T = 0.750                       # bottom (Section A-A .750); front edge behind the fronts, covered by them
BOTTOM_Z = KICK_H                      # fronts start .125 above this line and overlap the bottom's front edge
KICK_T, KICK_SETBACK = 0.75, 2.0       # kickplate under the bottom's front edge
SUBTOP_T = 0.75
DIV_T, DOOR_BAY = 0.75, 20.5           # divider; door bay clear width
FRONT_T = 0.75                         # door + drawer fronts (inset, flush with case front)
SHELF_T, SHELF_W, SHELF_D, SHELF_Z = 0.75, 20.45, 19.295, 21.0
# Reveals are CLEARANCE for moving parts: 1/8" only where a door/drawer could hit something
# (sides, other fronts, the stone top above). Fronts that cover the bottom panel need no gap below.
DOOR_W, DOOR_LEFT_GAP, TOP_GAP = 20.680, 0.135, 0.130
DRW_W, REVEAL = 30.935, 0.125
BOTTOM_GAP = 0.0                       # fronts overlap the bottom panel -> nothing below to collide with
BOX_H, BOX_D, BOX_TOP_DROP = 7.0, 18.0, 1.688   # drawer box height/depth; top below top of its front
BOX_SIDE_T, BOX_BOTTOM_T, SLIDE_GAP = 0.5, 0.25, 0.5

# ---- derived ------------------------------------------------------------------
IN_W = W - 2 * SIDE_T                 # 52
BACK_Y = D - BACK_INSET - BACK_T      # front face of the back = 20.25
BOTTOM_TOP = BOTTOM_Z + BOTTOM_T
DIV_X = SIDE_T + DOOR_BAY
DRW_BAY_X0, DRW_BAY_X1 = DIV_X + DIV_T, W - SIDE_T
FRONT_TOP = H - TOP_GAP
FRONT_BOTTOM = KICK_H + BOTTOM_GAP
DOOR_H = FRONT_TOP - FRONT_BOTTOM                       # 32.745
DRW_H = (FRONT_TOP - FRONT_BOTTOM - 2 * REVEAL) / 3     # 3 equal fronts (drawing: EQ)
DRW_X = W - SIDE_T - REVEAL - DRW_W

PANELS: dict[str, tuple[float, float, float, float, float, float]] = {
    "LEFT SIDE":  (0, 0, 0, SIDE_T, D, H),
    "RIGHT SIDE": (W - SIDE_T, 0, 0, SIDE_T, D, H),
    "BACK":       (SIDE_T, BACK_Y, BOTTOM_Z, IN_W, BACK_T, H - BOTTOM_Z),
    "BOTTOM":     (SIDE_T, FRONT_T, BOTTOM_Z, IN_W, BACK_Y - FRONT_T, BOTTOM_T),
    "KICKPLATE":  (SIDE_T, KICK_SETBACK, 0, IN_W, KICK_T, KICK_H),
    # subtop and divider sit BEHIND the inset fronts (fronts overlap them in X / Z)
    "SUBTOP":     (SIDE_T, FRONT_T, H - SUBTOP_T, IN_W, BACK_Y - FRONT_T, SUBTOP_T),
    "DIVIDER":    (DIV_X, FRONT_T, BOTTOM_TOP, DIV_T, BACK_Y - FRONT_T, H - SUBTOP_T - BOTTOM_TOP),
    "SHELF":      (SIDE_T + (DOOR_BAY - SHELF_W) / 2, BACK_Y - SHELF_D, SHELF_Z, SHELF_W, SHELF_D, SHELF_T),
    "DOOR":       (SIDE_T + DOOR_LEFT_GAP, 0, FRONT_TOP - DOOR_H, DOOR_W, FRONT_T, DOOR_H),
}
for i in range(3):  # drawer 1 = top
    n = i + 1
    ftop = FRONT_TOP - i * (DRW_H + REVEAL)
    PANELS[f"DRAWER {n} FRONT"] = (DRW_X, 0, ftop - DRW_H, DRW_W, FRONT_T, DRW_H)
    bx0, bx1 = DRW_BAY_X0 + SLIDE_GAP, DRW_BAY_X1 - SLIDE_GAP
    by0, by1 = FRONT_T, FRONT_T + BOX_D
    bz1 = ftop - BOX_TOP_DROP
    bz0 = bz1 - BOX_H
    t = BOX_SIDE_T
    PANELS[f"DRAWER {n} BOX SIDE L"] = (bx0, by0, bz0, t, BOX_D, BOX_H)
    PANELS[f"DRAWER {n} BOX SIDE R"] = (bx1 - t, by0, bz0, t, BOX_D, BOX_H)
    PANELS[f"DRAWER {n} BOX FRONT"] = (bx0 + t, by0, bz0, bx1 - bx0 - 2 * t, t, BOX_H)
    PANELS[f"DRAWER {n} BOX BACK"] = (bx0 + t, by1 - t, bz0, bx1 - bx0 - 2 * t, t, BOX_H)
    PANELS[f"DRAWER {n} BOX BOTTOM"] = (bx0 + t, by0 + t, bz0, bx1 - bx0 - 2 * t, BOX_D - 2 * t, BOX_BOTTOM_T)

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
    doc = (await call("new_part", template=Company, name="PARTNO_Dresser_Base_Door_3_Drawer"))["document"]
    print("document:", doc, flush=True)
    for name, (x, y, z, w, d, h) in PANELS.items():
        await call("add_body", document=doc, name=name)
        r = await call("add_panel", document=doc, x_mm=x * IN, y_mm=y * IN, z_mm=z * IN,
                       width_mm=w * IN, depth_mm=d * IN, height_mm=h * IN)
        exp = w * d * h * IN ** 3
        got = r["changes"]["created"].get(name, 0)
        check(f"{name} {w:.3f} x {d:.3f} x {h:.3f}", r["placement_check"] == "ok" and abs(got - exp) < 1
              and not r["changes"].get("volume_change_mm3"), f"vol {got:,.1f}")

    b = await call("list_bodies", document=doc)
    bodies = b["design_bodies"]
    lo = [min(x["bbox_min_mm"][i] for x in bodies) for i in range(3)]
    hi = [max(x["bbox_max_mm"][i] for x in bodies) for i in range(3)]
    size_in = [round((h - l) / IN, 3) for l, h in zip(lo, hi)]
    check("overall 54 x 23.75 x 36.875", size_in == [W, D, H], str(size_in))
    check(f"{len(PANELS)} design bodies", len(bodies) == len(PANELS), str(len(bodies)))

    boxes = {x["name"]: (x["bbox_min_mm"], x["bbox_max_mm"]) for x in bodies}
    names = list(boxes)
    clashes = []
    for i, a in enumerate(names):
        for c in names[i + 1:]:
            ov = [min(boxes[a][1][k], boxes[c][1][k]) - max(boxes[a][0][k], boxes[c][0][k]) for k in range(3)]
            if all(o > 0.01 for o in ov):
                clashes.append((a, c, [round(o / IN, 3) for o in ov]))
    check("no overlapping bodies", not clashes, str(clashes))

    # reveals between fronts (gaps measured on the model)
    def box(n):  # inches
        return [v / IN for v in boxes[n][0]], [v / IN for v in boxes[n][1]]
    door, d1, d2, d3 = box("DOOR"), box("DRAWER 1 FRONT"), box("DRAWER 2 FRONT"), box("DRAWER 3 FRONT")
    gaps = {"door-left side": door[0][0] - SIDE_T, "door-drawers": d1[0][0] - door[1][0],
            "drawers-right side": (W - SIDE_T) - d1[1][0], "top": H - d1[1][2],
            "drawer 1-2": d1[0][2] - d2[1][2], "drawer 2-3": d2[0][2] - d3[1][2],
            "drawer 3-kick zone": d3[0][2] - KICK_H, "door bottom": door[0][2] - KICK_H}
    bot = box("BOTTOM")
    covered = all(f[0][2] < bot[1][2] and f[0][1] < bot[0][1] for f in (door, d3))
    eq = [round(f[1][2] - f[0][2], 3) for f in (d1, d2, d3)]
    check("drawer fronts equal height", len(set(eq)) == 1, f"{eq}, door {door[1][2] - door[0][2]:.3f}")
    check("door + bottom drawer front cover the bottom's front edge (Section A-A)",
          abs(bot[0][2] - KICK_H) < 1e-3 and abs(bot[0][1] - FRONT_T) < 1e-3 and covered,
          f"bottom z {bot[0][2]:.3f}-{bot[1][2]:.3f}, front y={bot[0][1]:.3f}; door bottom z={door[0][2]:.3f}")
    gaps = {k: round(v, 3) for k, v in gaps.items()}
    check("reveals: .135 left, .130 top, .125 between fronts/sides, 0 at the covered bottom",
          gaps == {"door-left side": 0.135, "door-drawers": 0.125, "drawers-right side": 0.125, "top": 0.13,
                   "drawer 1-2": 0.125, "drawer 2-3": 0.125, "drawer 3-kick zone": 0.0, "door bottom": 0.0},
          json.dumps(gaps))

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
        fails = [r for r in results if not r[1]]
        for label, ok, detail in fails:
            print(f"FAIL  {label}  | {detail}")
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
