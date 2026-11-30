"""List the solid bodies of a designer STEP file (read-only): brep id, name, face count, B-spline face count and
vertex bounding box in Solid Edge axes (inches: X, Y = -Z_sw so front = -Y, Z = Y_sw up).
The brep id is what sections_kit.step_sections(step, brep_id, ...) needs.
Usage (any Python, no extra packages): python -I step_bodies.py "<file.step>" """
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step_nurbs import Model  # noqa: E402


def bodies(mdl: Model) -> list[dict]:
    out = []
    for n, body in mdl.ents.items():
        if not (body.startswith("MANIFOLD_SOLID_BREP") or body.startswith("BREP_WITH_VOIDS")):
            continue
        name = re.search(r"'([^']*)'", body)
        faces = mdl.faces(n)
        pts, bsp = [], 0
        for f in faces:
            bsp += "B_SPLINE_SURFACE" in mdl.ents[mdl.refs(f)[-1]]
            try:
                pts += mdl.vertices(f)
            except Exception:  # noqa: BLE001
                pass
        bb = None
        if pts:
            bb = [round(min(p[i] for p in pts), 3) for i in range(3)] + [round(max(p[i] for p in pts), 3) for i in range(3)]
        out.append({"brep_id": n, "name": name.group(1) if name else "", "faces": len(faces), "bspline_faces": bsp,
                    "bbox_in": bb})
    return out


if __name__ == "__main__":
    for b in bodies(Model(sys.argv[1])):
        bb = b["bbox_in"]
        box = (f"x {bb[0]:.2f}..{bb[3]:.2f}  y {bb[1]:.2f}..{bb[4]:.2f}  z {bb[2]:.2f}..{bb[5]:.2f}") if bb else "-"
        print(f"#{b['brep_id']:<7} {b['name'][:40]:<40} faces {b['faces']:>3} (B-spline {b['bspline_faces']:>3})  {box}")
