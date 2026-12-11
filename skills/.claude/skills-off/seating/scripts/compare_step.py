"""LEARNING step: overlay side sections of the designer's STEP (RED) and my build (BLUE, exported with the export
tool) at the same width planes -> one PNG, plus the depth / height range of every sliced loop.
Read-only, system Python (PIL): python -I compare_step.py <designer.step> <my_export.stp> --at -20 [--at -41.25]
    [--ref-up z|-y|y|-z] [--my-up ...] [--out compare.png]
Both files are aligned on the FLOOR (lowest vertex) and the FRONT (front-most sliced point). Up axes are guessed
like step_dna.py (SolidWorks exports are often Y-up; an SE export reads as up = -y); force them if the plot is
rotated. Single-part STEPs only (assemblies: compare instances by hand with step_assembly.py).
<my_export> may instead be a JSON {name: [[depth, height], ...]} of my outlines (front 0, floor 0) - e.g.
a build's outline dump: profile-extruded bodies (long multi-span spline faces) fragment when sliced."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step_dna import UPS, guess_up, rows  # noqa: E402
from step_nurbs import Model  # noqa: E402
from step_slice import Slicer  # noqa: E402


def sections(path: str, planes: list[float], up: str | None) -> tuple[list, str]:
    mdl = Model(path)
    rs = rows(path)
    up = up or guess_up(rs)
    f = UPS[up]
    floor = min(min(f((x, y, z))[2] for x in (r["bb"][0], r["bb"][3]) for y in (r["bb"][1], r["bb"][4])
                    for z in (r["bb"][2], r["bb"][5])) for r in rs)
    loops = []
    for r in rs:
        bid = int(r["name"].rsplit("#", 1)[1])
        for x in planes:
            if not (r["bb"][0] - 1e-6 <= x <= r["bb"][3] + 1e-6):
                continue
            try:
                for lp in Slicer(mdl, bid).section(0, x):
                    pts = [f(p) for p in lp]
                    loops.append((r["name"], x, [(p[1], p[2] - floor) for p in pts]))
            except Exception as e:  # noqa: BLE001
                print(f"  {Path(path).name} {r['name']} x={x}: slice failed {type(e).__name__}")
    return loops, up


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ref")
    ap.add_argument("mine")
    ap.add_argument("--at", type=float, action="append", required=True)
    ap.add_argument("--ref-up")
    ap.add_argument("--my-up")
    ap.add_argument("--out", default="compare_side.png")
    a = ap.parse_args()
    from PIL import Image, ImageDraw
    ref, ru = sections(a.ref, a.at, a.ref_up)
    if a.mine.lower().endswith(".json"):
        # my outlines straight from the build script ({name: [[y, z], ...]}, front 0, floor 0): exact, and avoids
        # slicing my own export (long multi-span spline faces of profile extrusions fragment in step_slice)
        import json
        mine = [(n, 0.0, [tuple(p) for p in lp]) for n, lp in json.loads(Path(a.mine).read_text()).items()]
        mu = "json"
    else:
        mine, mu = sections(a.mine, a.at, a.my_up)
    for lst in ((ref, mine) if mu != "json" else (ref,)):
        if lst:
            front = min(p[0] for _, _, lp in lst for p in lp)
            for i, (n, x, lp) in enumerate(lst):
                lst[i] = (n, x, [(y - front, z) for y, z in lp])
    allp = [p for _, _, lp in ref + mine for p in lp]
    D, H = max(p[0] for p in allp) + 1, max(p[1] for p in allp) + 1
    S, PAD = 22, 40
    img = Image.new("RGB", (int(D * S + 2 * PAD), int(H * S + 2 * PAD)), "white")
    dr = ImageDraw.Draw(img)

    def P(y, z):
        return (PAD + y * S, PAD + (H - z) * S)
    for g in range(0, int(max(D, H)) + 2, 2):
        dr.line([P(g, 0), P(g, H)], fill=(235, 235, 235))
        dr.line([P(0, g), P(D, g)], fill=(235, 235, 235))
    for lst, col in ((ref, (220, 30, 30)), (mine, (30, 60, 220))):
        for _, _, lp in lst:
            if len(lp) > 2:
                dr.line([P(*p) for p in lp] + [P(*lp[0])], fill=col, width=2)
    dr.text((PAD, 8), f"side sections at x = {a.at} in, grid 2 in: RED = designer STEP (up {ru}), "
                      f"BLUE = my build (up {mu}); front + floor aligned", fill="black")
    img.save(a.out)
    print(a.out)
    for tag, lst in (("REF ", ref), ("MINE", mine)):
        for n, x, lp in lst:
            if len(lp) > 2:
                ys, zs = [p[0] for p in lp], [p[1] for p in lp]
                print(f"{tag} x={x:7.2f} {n[:30]:<30} depth {min(ys):6.2f}..{max(ys):6.2f}  "
                      f"height {min(zs):6.2f}..{max(zs):6.2f}")
