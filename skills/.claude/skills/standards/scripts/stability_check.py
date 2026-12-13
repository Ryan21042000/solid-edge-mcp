"""Tip-over checks from a Solid Edge model's per-body mass properties (standard library only).

    python stability_check.py csu   <input.json>   clothing storage unit, ASTM F2057-23 (STURDY) tests 9.2.1-9.2.3
    python stability_check.py table <input.json>   table, 125 lb test weight 1 in. inside the top edge (BIFMA X5.5)

Input = JSON (see references/stability.md for the fields). Bodies come from get_mass_properties(document):
name, volume_mm3, center_of_mass_mm; mass = volume x density of the body's material (lb/ft3 table below), or give
"mass_lb" directly. Lengths in the input are model units ("units": "mm" default, or "in"); the report is in in / lb.
This is a CALCULATION, not the lab test: report it as "calculated", with the margins.
"""
from __future__ import annotations

import json
import math
import sys

IN = 25.4
FT3_IN3 = 1728.0
# lb/ft3, company stability work instruction (Solid Edge material in brackets)
DENSITY_LB_FT3 = {
    "panel": 45.0,     # standard panels [M2]; levelers, grommets, pulls count as panel
    "stone": 152.0,    # quartz [Quartz]; 152 for every check (user 2026-12-13; the communal WI's 144 not used)
    "steel": 489.0,    # metal [Steel]; model tubing as tubing, not solid
    "glass": 162.0,    # glass [Glass, general industrial]
    "wood": 39.0,      # solid wood [Wood, Oak]
}
CLOTHING_LB_FT3 = 8.5
MAX_HANDHOLD_IN = 56.0
CHILD_LB = 60.0
PULL_LBF = 10.0
BLOCK_IN = 0.43
TABLE_LOAD_LB = 125.0


def fail(msg: str) -> None:
    print(json.dumps({"error": msg}, indent=2))
    sys.exit(1)


class Frame:
    """Model coordinates -> inches; floor frame: 'up' height above the floor, 'back' distance toward the back."""

    def __init__(self, data: dict):
        self.k = 1.0 / IN if data.get("units", "mm") == "mm" else 1.0
        fr = data.get("frame", {})
        up, front = fr.get("up", "+z"), fr.get("front", "-y")
        self.ui, self.us = "xyz".index(up[1]), (1 if up[0] == "+" else -1)
        self.fi, self.fs = "xyz".index(front[1]), (1 if front[0] == "+" else -1)
        if self.ui == self.fi:
            fail("frame: up and front must be different axes")
        self.wi = 3 - self.ui - self.fi
        if "floor" not in data:
            fail("floor (model coordinate of the floor along the up axis) is required, e.g. bbox_mm min z")
        self.floor = float(data["floor"])

    def length(self, v: float) -> float:
        return v * self.k

    def up(self, p: list[float]) -> float:
        return (p[self.ui] - self.floor) * self.us * self.k

    def back(self, p_or_v) -> float:
        """Distance toward the back (model coordinate along the front axis, sign flipped), inches."""
        v = p_or_v[self.fi] if isinstance(p_or_v, (list, tuple)) else p_or_v
        return -v * self.fs * self.k

    def across(self, p: list[float]) -> float:
        return p[self.wi] * self.k

    def plan(self, p: list[float]) -> tuple[float, float]:
        """(across, back) floor-plan coordinates in inches of a 3D or 2D (across, along-front-axis) point."""
        if len(p) == 2:
            return p[0] * self.k, self.back(p[1])
        return self.across(p), self.back(p)


def body_masses(data: dict, fr: Frame) -> list[dict]:
    dens = dict(DENSITY_LB_FT3)
    dens.update(data.get("densities_lb_ft3", {}))
    default = data.get("default_material", "panel")
    out = []
    for b in data.get("bodies", []):
        com = b.get("center_of_mass_mm") or b.get("center")
        if com is None:
            fail(f"body {b.get('name')}: no center of mass (update physical properties in Solid Edge first)")
        if "mass_lb" in b:
            m = float(b["mass_lb"])
        else:
            mat = b.get("material", default)
            if mat not in dens:
                fail(f"body {b.get('name')}: unknown material '{mat}' (known: {sorted(dens)})")
            vol_in3 = float(b["volume_mm3"]) / IN ** 3 if "volume_mm3" in b else float(b["volume_in3"])
            m = vol_in3 / FT3_IN3 * dens[mat]
        out.append({"name": b.get("name", "?"), "m": m, "p": com})
    if not out:
        fail("no bodies")
    return out


def r(v: float, n: int = 2) -> float:
    return round(v, n)


# ---------------------------------------------------------------- clothing storage unit (ASTM F2057-23)

def csu(data: dict) -> dict:
    fr = Frame(data)
    bodies = body_masses(data, fr)
    pivot = fr.back(data["front_support"])           # front tip line (front edge of front feet / levelers)
    rear = fr.back(data["rear_support"])             # back edge of the rearmost floor supports
    span = rear - pivot
    if span <= 0:
        fail("rear_support must be behind front_support")
    drawers = data.get("drawers", [])
    names = {b["name"] for b in bodies}
    for d in drawers:
        missing = [n for n in d.get("bodies", []) if n not in names]
        if missing:
            fail(f"drawer {d.get('name')}: bodies not in the body list: {missing}")

    total = sum(b["m"] for b in bodies)
    height = max(fr.up(b["p"]) for b in bodies)  # rough; overall height should come from data["height"]
    height = float(data.get("height_in", fr.length(data["height"]) if "height" in data else height))

    # enclosed storage volume (5.4): drawers W x D x H, H < 3 in. excluded; other closed storage x 50 %
    ext_vol = 0.0
    for d in drawers:
        w, dd, h = (fr.length(v) for v in d["inside"])
        d["_vol_ft3"] = w * dd * h / FT3_IN3 if h >= 3.0 else 0.0
        ext_vol += d["_vol_ft3"]
    other_vol = float(data.get("other_storage_ft3", 0.0)) * 0.5
    storage = ext_vol + other_vol
    in_scope = height >= 27.0 and total >= 30.0 and storage >= 3.2

    moving = {n: d for d in drawers for n in d.get("bodies", [])}

    def points(extended: bool, loaded: bool) -> list[tuple[float, float, float, str]]:
        """(mass lb, back in, up in, label) with drawers pulled out by their travel."""
        pts = []
        for b in bodies:
            bk, up = fr.back(b["p"]) - pivot, fr.up(b["p"])
            d = moving.get(b["name"])
            if extended and d:
                bk -= fr.length(d["travel"])
            pts.append((b["m"], bk, up, b["name"]))
        if loaded:
            for d in drawers:
                c = d["bottom_center"]
                bk = fr.back(c) - pivot - (fr.length(d["travel"]) if extended else 0.0)
                pts.append((d["_vol_ft3"] * CLOTHING_LB_FT3, bk, fr.up(c), f"clothing {d['name']}"))
        return pts

    def split(pts, tilt: float = 0.0) -> tuple[float, float]:
        """(resisting, overturning) moments about the front tip line, lb-in. tilt = forward lean (rad)."""
        c, s = math.cos(tilt), math.sin(tilt)
        arms = [m * (bk * c - up * s) for m, bk, up, _ in pts]
        return sum(a for a in arms if a > 0), -sum(a for a in arms if a < 0)

    def moment(pts, tilt: float = 0.0) -> float:
        res, ovr = split(pts, tilt)
        return res - ovr

    def cg(pts) -> dict:
        m = sum(p[0] for p in pts)
        return {"mass_lb": r(m, 1), "behind_tip_line_in": r(sum(p[0] * p[1] for p in pts) / m),
                "height_in": r(sum(p[0] * p[2] for p in pts) / m)}

    def verdict(resist: float, overturn: float) -> dict:
        net = resist - overturn
        return {"resisting_lb_in": r(resist, 1), "overturning_lb_in": r(overturn, 1), "net_lb_in": r(net, 1),
                "ratio": r(resist / overturn, 2) if overturn > 0 else None,
                "result": "PASS (calculated)" if net > 0 else "FAIL (calculated)"}

    tests = {}
    # 9.2.1 simulated clothing load: all extended, loaded only if >= 50 % of storage volume is extendible
    load_ok = storage > 0 and ext_vol / storage >= 0.5
    p1 = points(True, load_ok)
    tests["9.2.1 clothing load"] = {"drawers_loaded": load_ok, "cg": cg(p1), **verdict(*split(p1))}

    # 9.2.2 10 lbf horizontal at the highest hand-hold <= 56 in., empty unit, all extended
    def handhold(d) -> float | None:
        cands = [fr.up(d["front_top"]) - 0.25] if "front_top" in d else []
        if "pull" in d:
            cands.append(fr.up(d["pull"]))
        ok = [h for h in cands if h <= MAX_HANDHOLD_IN]
        return max(ok) if ok else None
    hh = [(handhold(d), d["name"]) for d in drawers]
    hh = [x for x in hh if x[0] is not None]
    p2 = points(True, False)
    res2, ovr2 = split(p2)
    if hh:
        h, name = max(hh)
        tests["9.2.2 horizontal 10 lbf"] = {"at": name, "force_height_in": r(h), "cg": cg(p2),
                                            **verdict(res2, ovr2 + PULL_LBF * h)}
    else:
        tests["9.2.2 horizontal 10 lbf"] = {"note": "no drawer hand-hold <= 56 in. given (doors: check by hand)"}

    # 9.2.3 carpet + child: 0.43 in. blocks under the rear supports, 60 lb on the front top edge of each drawer
    tilt = math.atan2(BLOCK_IN, span)
    # company rule (user 2026-12-13): drawers LOADED in 9.2.3 (CPSC summary), not empty as the ASTM text says
    for loaded, key in ((True, "9.2.3 carpet + 60 lb (drawers loaded)"),):
        worst = None
        base = points(True, loaded)
        for d in drawers:
            if "front_top" not in d:
                continue
            ft = d["front_top"]
            bk = fr.back(ft) - pivot - fr.length(d["travel"])
            pts = base + [(CHILD_LB, bk, fr.up(ft), f"60 lb on {d['name']}")]
            net = moment(pts, tilt)
            if worst is None or net < worst[0]:
                worst = (net, d["name"], pts)
        if worst is None:
            tests[key] = {"note": "no drawer front_top given"}
            continue
        _net, name, pts = worst
        tests[key] = {"worst_drawer": name, "tilt_deg": r(math.degrees(tilt), 3), "cg": cg(pts),
                      **verdict(*split(pts, tilt))}

    return {"check": "clothing storage unit, ASTM F2057-23 tests 9.2.1-9.2.3 (calculated, not the lab test)",
            "unit": {"mass_lb": r(total, 1), "height_in": r(height, 2), "tip_line_to_rear_support_in": r(span, 2),
                     "storage_ft3": r(storage, 2), "extendible_ft3": r(ext_vol, 2)},
            "in_scope": in_scope,
            "scope_rule": "freestanding clothing storage, >= 27 in. tall AND >= 30 lb AND >= 3.2 ft3 enclosed storage",
            "tests": tests,
            "always": "anti-tip device included with every in-scope unit (it may NOT be used to pass); "
                      "permanent warning label (see references/sturdy.md)"}


# ---------------------------------------------------------------- tables (BIFMA X5.5 style edge load)

def hull(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set(pts))
    if len(pts) < 3:
        fail("supports: need at least 3 floor contact points")

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]  # counter-clockwise


def inside_margin(poly, p) -> float:
    """Signed distance (in) from p to the support polygon edge: + inside (stable), - outside (tips)."""
    best = math.inf
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ex, ey = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(ex, ey)
        best = min(best, (ex * (p[1] - a[1]) - ey * (p[0] - a[0])) / ln)  # CCW: left of edge = inside
    return best


def top_path(top: dict, fr: Frame, inset: float) -> tuple[list[tuple[float, float]], float]:
    """Load points 1 in. inside the top edge, every ~0.25 in., and the top's longest size."""
    step = 0.25
    if "circle" in top:
        cx, cy, rad = top["circle"]
        cx, cy = fr.plan([cx, cy])
        rr = fr.length(rad) - inset
        n = max(16, int(2 * math.pi * rr / step))
        return [(cx + rr * math.cos(2 * math.pi * i / n), cy + rr * math.sin(2 * math.pi * i / n))
                for i in range(n)], 2 * fr.length(rad)
    if "rect" in top:
        x0, y0, x1, y1 = top["rect"]
        pts = [fr.plan([x0, y0]), fr.plan([x1, y0]), fr.plan([x1, y1]), fr.plan([x0, y1])]
    elif "outline" in top:
        pts = [fr.plan(p) for p in top["outline"]]
    else:
        fail("top: give circle [cx, cy, r], rect [x0, y0, x1, y1] or outline [[x, y], ...] (model across / front axes)")
    # make CCW, then offset each edge inward by `inset` and sample it
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
               for i in range(len(pts)))
    if area < 0:
        pts.reverse()
    size = max(math.dist(a, b) for a in pts for b in pts)
    out = []
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        ex, ey = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(ex, ey)
        nx, ny = -ey / ln * inset, ex / ln * inset  # inward (left) normal
        n = max(1, int(ln / step))
        out += [(a[0] + ex * t / n + nx, a[1] + ey * t / n + ny) for t in range(n)]
    return out, size


def table(data: dict) -> dict:
    fr = Frame(data)
    bodies = body_masses(data, fr)
    sup = hull([fr.plan(p) for p in data["supports"]])
    w = sum(b["m"] for b in bodies)
    cx = sum(b["m"] * fr.across(b["p"]) for b in bodies) / w
    cy = sum(b["m"] * fr.back(b["p"]) for b in bodies) / w
    load = float(data.get("load_lb", TABLE_LOAD_LB))
    path, size = top_path(data["top"], fr, float(data.get("inset_in", 1.0)))
    two = size > 72.0 if "two_loads" not in data else bool(data["two_loads"])
    spacing = float(data.get("load_spacing_in", 36.0))

    worst = None
    for i, p in enumerate(path):
        loads = [p]
        if two:  # second load 36 in. away along the same path (both directions tried by the loop)
            j = min(range(len(path)), key=lambda k: abs(math.dist(path[k], p) - spacing)
                    if k != i else math.inf)
            loads.append(path[j])
        mt = w + load * len(loads)
        gx = (w * cx + load * sum(q[0] for q in loads)) / mt
        gy = (w * cy + load * sum(q[1] for q in loads)) / mt
        mg = inside_margin(sup, (gx, gy))
        if worst is None or mg < worst[0]:
            worst = (mg, loads, (gx, gy), mt)
    mg, loads, g, mt = worst
    return {"check": "table tip, test weight(s) 125 lb, 1 in. inside the top edge, least stable position "
                     "(calculated, not the lab test)",
            "unit": {"mass_lb": r(w, 1), "cg_plan_in": [r(cx), r(cy)],
                     "cg_margin_unloaded_in": r(inside_margin(sup, (cx, cy)))},
            "two_loads_36in": two,
            "worst_load_points_in": [[r(q[0]), r(q[1])] for q in loads],
            "combined_cg_plan_in": [r(g[0]), r(g[1])],
            "margin_in": r(mg),
            "note": "margin = distance of the combined center of mass inside the support outline "
                    "(levelers / legs / base edge); negative = tips",
            "result": "PASS (calculated)" if mg > 0 else "FAIL (calculated)"}


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] not in ("csu", "table"):
        print(__doc__)
        sys.exit(2)
    with open(sys.argv[2], encoding="utf8") as f:
        data = json.load(f)
    print(json.dumps(csu(data) if sys.argv[1] == "csu" else table(data), indent=2))


if __name__ == "__main__":
    main()
