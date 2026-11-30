"""List the PLACED bodies of a designer STEP ASSEMBLY (read-only; SolidWorks AP214 exports): one line per instance -
product name, brep id(s), the placement (assembly transform) and the world bounding box in Solid Edge axes (inches:
X, Y = -Z_sw so front = -Y, Z = Y_sw up). Also counts BREP_WITH_VOIDS solids (hollow upholstery, which
step_bodies.py lists too). For a single-part STEP the placement is identity.
Usage (any Python, no extra packages): python -I step_assembly.py "<file.step>" [--json out.json]

The placement maps the part's own coordinates to the assembly: p_world = loc + x*ref + y*(axis x ref) + z*axis (SW
coordinates), then SE = (x, -z, y). sections_kit works in PART coordinates: apply `placement` to its points, or
slice in part coordinates and transform the sections (the JSON carries loc / axis / ref per instance)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step_nurbs import Model  # noqa: E402

SOLIDS = ("MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS")


def raw_point(mdl: Model, n: int) -> tuple[float, float, float]:
    return tuple(float(v) for v in re.search(r"\(([^()]*)\)\s*\)\s*$", mdl.ents[n]).group(1).split(","))


def placement(mdl: Model, n: int) -> dict:
    """AXIS2_PLACEMENT_3D -> {loc, axis, ref} in SW coordinates."""
    r = mdl.refs(n)
    loc = raw_point(mdl, r[0])
    axis = raw_point(mdl, r[1]) if len(r) > 1 else (0.0, 0.0, 1.0)
    ref = raw_point(mdl, r[2]) if len(r) > 2 else (1.0, 0.0, 0.0)
    return {"loc": loc, "axis": axis, "ref": ref}


def apply(pl: dict, p):
    ax, rf, lc = pl["axis"], pl["ref"], pl["loc"]
    yv = (ax[1] * rf[2] - ax[2] * rf[1], ax[2] * rf[0] - ax[0] * rf[2], ax[0] * rf[1] - ax[1] * rf[0])
    return tuple(lc[i] + p[0] * rf[i] + p[1] * yv[i] + p[2] * ax[i] for i in range(3))


def to_se(p):
    return (p[0], -p[2], p[1])


def solid_points(mdl: Model, brep: int) -> list:
    pts = []
    for f in mdl.faces(brep):
        try:
            pts += [(x, z, -y) for (x, y, z) in mdl.vertices(f)]   # back to raw SW (Model.point converts)
        except Exception:  # noqa: BLE001
            pass
    return pts


def product_name(mdl: Model, pd: int) -> str:
    pdf = mdl.refs(pd)[0]                      # PRODUCT_DEFINITION(id, desc, formation, ctx)
    prod = mdl.refs(pdf)[0]                    # PRODUCT_DEFINITION_FORMATION(.., product)
    m = re.search(r"'([^']*)'", mdl.ents[prod])
    return m.group(1) if m else ""


def instances(mdl: Model) -> list[dict]:
    # shape rep -> solids
    rep_solids: dict[int, list[int]] = {}
    for n, b in mdl.ents.items():
        if b.startswith("ADVANCED_BREP_SHAPE_REPRESENTATION") or b.startswith("MANIFOLDSOLID"):
            rep_solids[n] = [r for r in mdl.refs(n) if mdl.kind(r) in SOLIDS]
    shape_of: dict[int, list[int]] = {}       # SHAPE_REPRESENTATION -> solids (via plain SRR)
    for n, b in mdl.ents.items():
        if b.startswith("SHAPE_REPRESENTATION_RELATIONSHIP"):
            a, c = mdl.refs(n)[:2]
            for s, t in ((a, c), (c, a)):
                if t in rep_solids:
                    shape_of.setdefault(s, []).extend(rep_solids[t])
    out = []
    for n, b in mdl.ents.items():
        if not b.startswith("CONTEXT_DEPENDENT_SHAPE_REPRESENTATION"):
            continue
        rel, pds = mdl.refs(n)[:2]
        rb = mdl.ents[rel]
        reps = [int(x) for x in re.findall(r"REPRESENTATION_RELATIONSHIP \('[^']*','[^']*', #(\d+), #(\d+)", rb)[0]]
        idt = int(re.search(r"WITH_TRANSFORMATION \( #(\d+)", rb).group(1))
        p1, _p2 = mdl.refs(idt)[:2]
        nauo = mdl.refs(pds)[0]
        child_pd = mdl.refs(nauo)[1]
        child_rep = reps[1]
        solids = shape_of.get(child_rep, [])
        pl = placement(mdl, p1)
        pts = [to_se(apply(pl, p)) for s in solids for p in solid_points(mdl, s)]
        bb = ([round(min(p[i] for p in pts), 3) for i in range(3)] + [round(max(p[i] for p in pts), 3) for i in range(3)]
              if pts else None)
        out.append({"instance": re.search(r"'([^']*)'", mdl.ents[nauo]).group(1), "product": product_name(mdl, child_pd),
                    "solids": [{"brep_id": s, "kind": mdl.kind(s),
                                "name": (re.search(r"'([^']*)'", mdl.ents[s]) or [None, ""])[1]} for s in solids],
                    "placement_sw": pl, "bbox_in": bb})
    out.sort(key=lambda d: int(re.sub(r"\D", "", d["instance"]) or 0))
    return out


if __name__ == "__main__":
    mdl = Model(sys.argv[1])
    inst = instances(mdl)
    for d in inst:
        bb = d["bbox_in"]
        box = (f"x {bb[0]:7.2f}..{bb[3]:7.2f}  y {bb[1]:7.2f}..{bb[4]:7.2f}  z {bb[2]:6.2f}..{bb[5]:6.2f}") if bb else "-"
        sol = ", ".join(f"#{s['brep_id']}{'(voids)' if s['kind'] == 'BREP_WITH_VOIDS' else ''}" for s in d["solids"])
        print(f"{d['instance']:<6} {d['product'][:24]:<24} {sol:<34} {box}")
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(inst, indent=1))
