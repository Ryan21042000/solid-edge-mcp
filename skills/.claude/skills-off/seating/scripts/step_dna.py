"""Batch DESIGN-DNA extraction from designer STEP files (read-only, any Python, no extra packages).

For each STEP (single part or SolidWorks assembly) prints a compact markdown table, one row per placed body:
size W x D x H, Z range above the FLOOR (lowest point = 0), X/Y position relative to the piece's centre, and the
surface mix (B = B-spline faces, P = planar, C = cylinders/cones/tori, V = hollow BREP_WITH_VOIDS) with a role
guess (UPH = upholstery, LEG/BASE, FRAME/CASE, SMALL). Overall W x D x H on top.
Read it to fill `references/design-rules.md` - seat height = top of the seat cushion, arm height = top of the arms,
back pitch from the back cushion's box, etc. Boxes come from VERTICES: curved surfaces can bulge past them by a
few tenths (crowned cushion tops, rolled arms) - slice with step_slice.py where an exact number matters.

Up axis: guessed per file (the floor = the side most small bodies - feet, glides - touch); some exports are
Y-up. Give the DRAWING's overall height per file - `file.step=28` - and the orientation with that height wins
(take H from the TITLE BLOCK size line, e.g. 26"W x 31.75"D x 28"H - the dimension text comes out in random
order: reading a chair's depth as its height forced the wrong axis; the guess (-y) had been right). Or force --up.
Usage: python -I step_dna.py <a.step>[=H] [<b.step>[=H] ...] [--up z] [--md out.md]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step_assembly import instances, solid_points, to_se  # noqa: E402
from step_nurbs import Model  # noqa: E402

SOLIDS = ("MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS")


def face_mix(mdl: Model, brep: int) -> dict:
    mix = {"B": 0, "P": 0, "C": 0, "O": 0}
    for f in mdl.faces(brep):
        k = mdl.ents[mdl.refs(f)[-1]]
        if "B_SPLINE_SURFACE" in k:
            mix["B"] += 1
        elif k.startswith("PLANE"):
            mix["P"] += 1
        elif k.startswith(("CYLINDRICAL", "CONICAL", "TOROIDAL", "SPHERICAL")):
            mix["C"] += 1
        else:
            mix["O"] += 1
    return mix


def rows(path: str) -> list[dict]:
    mdl = Model(path)
    out = []
    inst = instances(mdl)
    if inst:
        for d in inst:
            if not d["bbox_in"]:
                continue
            mix = {"B": 0, "P": 0, "C": 0, "O": 0}
            voids = False
            for s in d["solids"]:
                for k, v in face_mix(mdl, s["brep_id"]).items():
                    mix[k] += v
                voids |= s["kind"] == "BREP_WITH_VOIDS"
            out.append({"name": d["product"] or d["instance"], "bb": d["bbox_in"], "mix": mix, "voids": voids})
    else:
        for n, body in mdl.ents.items():
            if not body.startswith(SOLIDS):
                continue
            pts = [to_se(p) for p in solid_points(mdl, n)]
            if not pts:
                continue
            bb = [min(p[i] for p in pts) for i in range(3)] + [max(p[i] for p in pts) for i in range(3)]
            name = body.split("'")[1] if "'" in body else f"#{n}"
            out.append({"name": f"{name} #{n}", "bb": bb, "mix": face_mix(mdl, n),
                        "voids": body.startswith("BREP_WITH_VOIDS")})
    return out


def role(r: dict, H: float) -> str:
    bb, m = r["bb"], r["mix"]
    w, d, h = bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]
    total = max(1, sum(m.values()))
    if max(w, d, h) < 1.5:
        return "SMALL"
    if r["voids"] or m["B"] / total > 0.4:
        return "UPH"
    if bb[5] - bb[2] < 0.6 * H and min(w, d) < 4 and h > 2 * min(w, d):
        return "LEG/BASE"
    return "FRAME/CASE"


UPS = {"z": lambda p: p, "-z": lambda p: (p[0], -p[1], -p[2]), "y": lambda p: (p[0], -p[2], p[1]),
       "-y": lambda p: (p[0], p[2], -p[1]), "x": lambda p: (-p[2], p[1], p[0]), "-x": lambda p: (p[2], p[1], -p[0])}


def reorient(rs: list[dict], up: str) -> list[dict]:
    f = UPS[up]
    out = []
    for r in rs:
        b = r["bb"]
        cs = [f((x, y, z)) for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])]
        out.append({**r, "bb": [min(c[i] for c in cs) for i in range(3)] + [max(c[i] for c in cs) for i in range(3)]})
    return out


def guess_up(rs: list[dict]) -> str:
    """The floor = the side that the most SMALL-footprint bodies (feet, glides, leg ends) touch."""
    best, score_best = "z", -1
    for up in UPS:
        t = reorient(rs, up)
        z0 = min(r["bb"][2] for r in t)
        score = sum(1 for r in t if r["bb"][2] - z0 < 0.3
                    and (r["bb"][3] - r["bb"][0]) * (r["bb"][4] - r["bb"][1]) < 40)
        if score > score_best or (score == score_best and up == "z"):
            best, score_best = up, score
    return best


def up_from_height(rs: list[dict], h: float) -> str:
    """The orientation whose overall height is closest to the drawing's (ties -> z, then y-up SW exports)."""
    def err(up):
        t = reorient(rs, up)
        return abs(max(r["bb"][5] for r in t) - min(r["bb"][2] for r in t) - h)
    return min(["z", "-y", "y", "-z", "x", "-x"], key=lambda u: err(u) + (0 if u in ("z", "-y") else 0.5))


def table(path: str, up: str | None = None, h: float | None = None) -> str:
    rs = rows(path)
    if not rs:
        return f"## {Path(path).name}\n(no solids)\n"
    up = up or (up_from_height(rs, h) if h else guess_up(rs))
    rs = reorient(rs, up)
    lo = [min(r["bb"][i] for r in rs) for i in range(3)]
    hi = [max(r["bb"][i + 3] for r in rs) for i in range(3)]
    cx, cy, z0 = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]
    W, D, H = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    lines = [f"## {Path(path).name}", f"Overall W {W:.2f} x D {D:.2f} x H {H:.2f} in  ({len(rs)} bodies; up = SE {up}"
             f"{' (re-oriented: CHECK which side is the front)' if up != 'z' else ''}; x/y from centre, front = -y "
             "for SE-oriented files, z above floor)", "",
             "| body | role | W | D | H | x | y | z | faces B/P/C |", "|---|---|---|---|---|---|---|---|---|"]
    rs.sort(key=lambda r: (r["bb"][2], r["bb"][0]))
    for r in rs:
        bb, m = r["bb"], r["mix"]
        lines.append(
            f"| {r['name'][:28]} | {role(r, H)}{' V' if r['voids'] else ''} | {bb[3]-bb[0]:.2f} | {bb[4]-bb[1]:.2f} | "
            f"{bb[5]-bb[2]:.2f} | {bb[0]-cx:.2f}..{bb[3]-cx:.2f} | {bb[1]-cy:.2f}..{bb[4]-cy:.2f} | "
            f"{bb[2]-z0:.2f}..{bb[5]-z0:.2f} | {m['B']}/{m['P']}/{m['C']} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    md = up = None
    if "--up" in args:
        i = args.index("--up")
        up = args[i + 1]
        del args[i:i + 2]
    if "--md" in args:
        i = args.index("--md")
        md = args[i + 1]
        del args[i:i + 2]
    parts = []
    for a in args:
        h = None
        if "=" in Path(a).name:
            a, hs = a.rsplit("=", 1)
            h = float(hs)
        try:
            parts.append(table(a, up, h))
        except Exception as e:  # noqa: BLE001
            parts.append(f"## {Path(a).name}\nFAILED: {type(e).__name__}: {e}\n")
    text = "\n".join(parts)
    print(text)
    if md:
        Path(md).write_text(text, encoding="utf-8")
