"""Real-world test: King Nightstand Left (PARTNO rev B, _sketch PDF) as a synchronous multi-body part.
Built only through the MCP tools (same path as Claude desktop); every step volume-checked.
Holes, pocket holes and the grommet are ignored (user request). Profile cutouts are included:
cord exit in the back (10 x 18) and the power-unit slot in the front skirt (5.276 x 1.890, R.225).

Model axes: X = width (left->right seen from the front), Y = depth (front->back), Z = up. Origin =
front-left-bottom corner of the LEFT-SIDE panel. Drawing units are inches; tools take mm.
Usage: .venv\\Scripts\\python.exe tests\\build_nightstand.py"""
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

# name: (x, y, z, width X, depth Y, height Z) in inches; derivation in the chat / CLAUDE.md
PANELS = {
    "LEFT-SIDE KNS":    (0.000, 0.000, 0.000, 1.000, 18.125, 29.000),
    "BACK KNS":         (1.000, 17.125, 0.000, 18.125, 1.000, 29.000),
    "RIGHT-SIDE KNS":   (17.920, 0.205, 0.000, 1.000, 16.920, 24.942),
    "TOP KNS":          (1.000, 0.125, 24.942, 18.000, 17.000, 1.058),
    "FRONT SKIRT KNS":  (1.000, 0.285, 20.942, 16.920, 0.750, 4.000),
    "SHELF KNS":        (1.000, 0.285, 11.134, 16.920, 12.920, 0.808),
    "DIVIDER WALL KNS": (1.000, 13.205, 0.000, 16.920, 0.750, 21.755),
}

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
    doc = (await call("new_part", template=Company, name="PARTNO_King_Nightstand_Left"))["document"]
    print("document:", doc, flush=True)

    for name, (x, y, z, w, d, h) in PANELS.items():
        await call("add_body", document=doc, name=name)
        r = await call("add_panel", document=doc, x_mm=x * IN, y_mm=y * IN, z_mm=z * IN,
                       width_mm=w * IN, depth_mm=d * IN, height_mm=h * IN)
        exp = w * d * h * IN3
        got = r["changes"]["created"].get(name, 0)
        others_same = not r["changes"].get("volume_change_mm3")
        check(f"{name} {w} x {d} x {h} in", r["placement_check"] == "ok" and abs(got - exp) < 1
              and others_same, f"vol {got:,.1f} mm3 (exp {exp:,.1f})")

    # power-unit slot in the front skirt: front plane (sketch x->X, y->Z, normal -Y); cut toward +Y
    p = await call("sketch_rectangle", document=doc, plane="front", x_mm=6.822 * IN, y_mm=21.997 * IN,
                   width_mm=5.276 * IN, height_mm=1.890 * IN, corner_radius_mm=0.225 * IN)
    r = await call("extrude", document=doc, profile_id=p["profile_id"], direction="reverse", mode="cut",
                   through_all=True, cut_bodies=["FRONT SKIRT KNS"])
    exp = -(5.276 * 1.890 - (4 - math.pi) * 0.225 ** 2) * 0.750 * IN3
    ch = r["changes"]["volume_change_mm3"]
    check("power-unit slot cuts only the skirt", set(ch) == {"FRONT SKIRT KNS"}
          and abs(ch["FRONT SKIRT KNS"] - exp) < 1, f"{ch} (exp {exp:,.1f})")

    # cord exit in the back: 10 x 18, X 4.460..14.460, Z 3.692..21.692
    p = await call("sketch_rectangle", document=doc, plane="front", x_mm=4.460 * IN, y_mm=3.692 * IN,
                   width_mm=10.000 * IN, height_mm=18.000 * IN)
    r = await call("extrude", document=doc, profile_id=p["profile_id"], direction="reverse", mode="cut",
                   through_all=True, cut_bodies=["BACK KNS"])
    exp = -10 * 18 * 1 * IN3
    ch = r["changes"]["volume_change_mm3"]
    check("cord exit cuts only the back", set(ch) == {"BACK KNS"} and abs(ch["BACK KNS"] - exp) < 1,
          f"{ch} (exp {exp:,.1f})")

    # overall envelope 19.125 W x 18.125 D x 29 H
    b = await call("list_bodies", document=doc)
    lo = [min(x["bbox_min_mm"][i] for x in b["design_bodies"]) for i in range(3)]
    hi = [max(x["bbox_max_mm"][i] for x in b["design_bodies"]) for i in range(3)]
    size_in = [round((h - l) / IN, 3) for l, h in zip(lo, hi)]
    check("overall 19.125 W x 18.125 D x 29 H", size_in == [19.125, 18.125, 29.0], str(size_in))
    check("7 design bodies", len(b["design_bodies"]) == 7, str([x["name"] for x in b["design_bodies"]]))

    # pairwise box overlap check (panels must touch, not intersect)
    boxes = {x["name"]: (x["bbox_min_mm"], x["bbox_max_mm"]) for x in b["design_bodies"]}
    clashes = []
    names = list(boxes)
    for i, a in enumerate(names):
        for c in names[i + 1:]:
            ov = [min(boxes[a][1][k], boxes[c][1][k]) - max(boxes[a][0][k], boxes[c][0][k]) for k in range(3)]
            if all(o > 0.01 for o in ov):
                clashes.append((a, c, [round(o, 2) for o in ov]))
    check("no overlapping panels (bounding boxes)", not clashes, str(clashes))

    await call("save_scratch", document=doc)
    shot = await call("rotate_view", document=doc, angle_deg=0, start_view="iso", fit=True)
    print("image:", shot and shot.get("image_path"))
    shot2 = await call("rotate_view", document=doc, angle_deg=180, axis="z", start_view="iso", fit=True)
    print("image (back):", shot2 and shot2.get("image_path"))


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
