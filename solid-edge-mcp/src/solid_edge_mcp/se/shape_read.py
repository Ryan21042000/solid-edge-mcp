"""read_shape / compare_shapes (G82): exact faces and edges of a body -> layers, holes, rounds and build steps.
Read-only: Faces / Edges / Geometry.Get*Data / GetPointAtParam / GetNormal only. Works on design and construction
bodies of any open part. The reading itself is pure geometry (shape_geom).
[LIVE 2026-12-24, dev/explore/shape_probe.py] Face.Tag / Edge.Tag = the same number for a shared edge wherever it is
reached from; Face.GetNormal points OUT of the material; Face.GetRange is ~0.008 mm loose (never used here);
GetPointAtParam / GetNormal take many points per call -> (params, flat list)."""
from __future__ import annotations

import json
import math
from typing import Any

from . import part
from . import shape_geom as G
from .design import _construction_bodies, _factor
from ..core.safety import unique_scratch_path
from ..core.util import safe

FACE_KINDS = {-1909484335: "plane", -114972029: "cylinder", -114972031: "cone", -114972025: "torus",
              -114972027: "sphere"}
IG_LINE, IG_CIRCLE = 167551109, 167551105
MAX_FACES = 1500


def find_body(doc: Any, name: str | None) -> tuple[str, Any]:
    """(name, Body): a design body, else a construction body; no name = the only design body."""
    designs = [(safe(lambda m=m: m.BodyName) or "", m) for m in part._design_models(doc)]
    if name is None:
        if len(designs) == 1:
            return designs[0][0], designs[0][1].Body
        raise ValueError(f"Say which body. Design bodies: {[n for n, _ in designs]}")
    cons = [(safe(lambda c=c: c.BodyName) or safe(lambda c=c: c.Name) or "", c) for c in _construction_bodies(doc)]
    for pool in (designs, cons):
        hits = [(n, m) for n, m in pool if n.lower() == name.strip().lower()]
        if len(hits) > 1:
            raise ValueError(f"Several bodies are named '{name}'; rename one first.")
        if hits:
            return hits[0][0], hits[0][1].Body
    raise ValueError(f"No body named '{name}'. Design bodies: {[n for n, _ in designs]}; "
                     f"construction bodies: {[n for n, _ in cons]}")


def _triples(r: Any) -> list[list[float]]:
    flat = r[-1] if isinstance(r[0], (tuple, list)) else r
    return [[float(v) for v in flat[i:i + 3]] for i in range(0, len(flat), 3)]


def _mm(p: Any) -> list[float]:
    return [float(v) * 1000 for v in p]


def _edge(e: Any, tag: int) -> dict:
    g = e.Geometry
    t = safe(lambda: g.Type)
    t0, t1 = e.GetParamExtents()
    n = 2 if t == IG_LINE else 33
    pts = [_mm(p) for p in _triples(e.GetPointAtParam(n, [t0 + (t1 - t0) * i / (n - 1) for i in range(n)], [0.0] * 3 * n))]
    out = {"id": tag, "kind": "line" if t == IG_LINE else "circle" if t == IG_CIRCLE else "other", "pts": pts,
           "closed": math.dist(pts[0], pts[-1]) < 1e-4, "faces": []}
    if t == IG_CIRCLE:
        c, ax, r = g.GetCircleData([0.0] * 3, [0.0] * 3)
        out.update(center=_mm(c), axis=[float(v) for v in ax], r=float(r) * 1000)
    return out


def _nurbs(g: Any) -> dict | None:
    """The B-spline behind a free-form face, poles in mm with u running fastest."""
    (ou, ov), (nu, nv), (ku, kv), rational = g.GetBSplineInfo([0] * 2, [0] * 2, [0] * 2)[:4]
    n = nu * nv
    poles, us, vs, w = g.GetBSplineData(n, ku, kv, n, [0.0] * 3 * n, [0.0] * ku, [0.0] * kv, [0.0] * n)
    return {"ou": ou, "ov": ov, "nu": nu, "nv": nv, "ku": list(us), "kv": list(vs),
            "poles": [_mm(poles[i:i + 3]) for i in range(0, 3 * n, 3)], "w": list(w) if rational else None}


def _round_radius(f: Any, k: int, uv: list[float]) -> float | None:
    """Radius (mm) when one of the two curvatures is the same all over the face = a rolling-ball round; + convex."""
    r = f.GetCurvatures(k, uv, [0.0] * 3 * k, [0.0] * k, [0.0] * k)
    for cs in (r[-2], r[-1]):
        lo, hi = min(cs), max(cs)
        if lo * hi > 0 and abs(hi - lo) < 1e-4 * abs(hi):
            return 2000.0 / (lo + hi)
    return None


def _loop_edges(lp: Any) -> list[int]:
    es = lp.Edges
    return [int(es.Item(i).Tag) for i in range(1, es.Count + 1)]


def _face(f: Any, tag: int) -> dict:
    g = f.Geometry
    kind = FACE_KINDS.get(safe(lambda: g.Type), "other")
    lo, hi = f.GetParamRange([0.0] * 2, [0.0] * 2)[:2]
    n = 1 if kind == "plane" else 7
    grid = [(i / (n - 1), j / (n - 1)) for i in range(n) for j in range(n)] if n > 1 else [(0.5, 0.5)]
    uv = [v for a, b in grid for v in (lo[0] + (hi[0] - lo[0]) * a, lo[1] + (hi[1] - lo[1]) * b)]
    k = len(grid)
    pts = [_mm(p) for p in _triples(f.GetPointAtParam(k, uv, [0.0] * 3 * k))]
    nrm = _triples(f.GetNormal(k, uv, [0.0] * 3 * k))
    out = {"id": tag, "kind": kind, "area": float(f.Area) * 1e6, "pt": pts[k // 2], "n": nrm[k // 2], "edges": [],
           "samples": list(zip(pts, nrm)) if kind != "plane" else [], "sweep": 0.0}
    if kind != "plane":
        on = safe(lambda: f.GetParamOnFace(k, uv, [False] * k)[-1])
        out["on"] = [bool(v) for v in on] if on is not None else [True] * k
    if kind == "other":
        out["nurbs"] = safe(lambda: _nurbs(g))
        out["round"] = safe(lambda: _round_radius(f, k, uv))
    loops = f.Loops
    if safe(lambda: loops.Count, 1) > 1:
        out["loops"] = [{"outer": bool(lp.IsOuterLoop), "edges": _loop_edges(lp)}
                        for lp in (loops.Item(i) for i in range(1, loops.Count + 1))]
    z = [0.0] * 3
    if kind == "cylinder":
        b, ax, r = g.GetCylinderData(z, z)
        out.update(base=_mm(b), axis=[float(v) for v in ax], r=float(r) * 1000, sweep=hi[0] - lo[0])
    elif kind == "cone":
        b, ax, r, half = g.GetConeData(z, z)[:4]
        out.update(base=_mm(b), axis=[float(v) for v in ax], r=float(r) * 1000, r2=abs(math.degrees(half)),
                   sweep=hi[0] - lo[0])
    elif kind == "torus":
        b, ax, r, r2 = g.GetTorusData(z, z)
        out.update(base=_mm(b), axis=[float(v) for v in ax], r=float(r) * 1000, r2=float(r2) * 1000, sweep=hi[0] - lo[0])
    elif kind == "sphere":
        b, r = g.GetSphereData(z)
        out.update(base=_mm(b), axis=[0.0, 0.0, 1.0], r=float(r) * 1000, sweep=hi[0] - lo[0])
    return out


def extract(body: Any) -> tuple[list[dict], dict[int, dict]]:
    """Every face and edge of a Body as plain numbers (mm)."""
    fs = body.Faces(1)
    if fs.Count > MAX_FACES:
        raise ValueError(f"The body has {fs.Count} faces; read_shape reads up to {MAX_FACES} (meshes and sculpted "
                         "imports are not a job for it).")
    faces, edges = [], {}
    for i in range(1, fs.Count + 1):
        f = fs.Item(i)
        tag = int(f.Tag)
        d = _face(f, tag)
        fe = f.Edges
        for k in range(1, (fe.Count if fe is not None else 0) + 1):
            e = fe.Item(k)
            et = int(e.Tag)
            if et not in edges:
                x = safe(lambda e=e, et=et: _edge(e, et))
                if x is None:                             # a point edge (cone tip, sphere pole)
                    continue
                edges[et] = x
            if et not in d["edges"]:
                d["edges"].append(et)
                edges[et]["faces"].append(tag)
        faces.append(d)
    return faces, edges


# ---- readable output ------------------------------------------------------------
def _n(v: Any, f: float, nd: int = 4) -> Any:
    if isinstance(v, (list, tuple)):
        return [_n(x, f, nd) for x in v]
    return round(v / f, nd) + 0.0


def _pts_out(pts: list, f: float) -> list:
    return [[*_n(p[:2], f), *([round(p[2], 6)] if len(p) > 2 and abs(p[2]) > 1e-9 else [])] for p in pts]


def _shape_out(lp: dict, f: float) -> dict:
    d = G.describe(lp["pts"])
    out = {k: (v if k in ("shape", "angle_deg") else _n(v, f)) for k, v in d.items()}
    if "angle_deg" in out:
        out["angle_deg"] = round(out["angle_deg"], 4)
    if out["shape"] not in ("circle", "rectangle"):
        if lp.get("free") or len(lp["pts"]) > 40:
            out.update(shape="free curve" if lp.get("free") else out["shape"], corners=len(lp["pts"]),
                       points="in the steps file")
        else:
            out["points"] = _pts_out(lp["pts"], f)
    return out


def _layer_out(x: dict, f: float) -> dict:
    out: dict[str, Any] = {"type": x["type"], "from": _n(x["from"], f), "to": _n(x["to"], f),
                           "height": _n(x["to"] - x["from"], f)}
    if x["type"] == "straight":
        out["outline"] = [_shape_out(lp, f) for lp in x["loops"] if lp["area"] > 0]
        inner = [_shape_out(lp, f) for lp in x["loops"] if lp["area"] < 0]
        if inner:
            out["openings"] = inner
        if x.get("rounds"):
            out["edge_rounds"] = [{"radius": _n(r["radius"], f), "at": _n(r["level"], f),
                                   "edges": r["segments"] if r["segments"] == "all" else len(r["segments"])}
                                  for r in x["rounds"]]
    elif x["type"] == "turned":
        out["center"] = _n(x["center"], f)
        out["profile_radius_height"] = _pts_out(x["profile"], f)
    elif x["type"] == "taper":
        out["start"] = [_shape_out({"pts": lp["start"]}, f) for lp in x["loops"]]
        out["end"] = [_shape_out({"pts": lp["end"]}, f) for lp in x["loops"]]
    return out


def _hole_out(h: dict, f: float) -> dict:
    out: dict[str, Any] = {"at": _n(h["start"], f), "into": [round(a, 6) + 0.0 for a in h["axis"]],
                           "through": h["through"], "depth": _n(h["parts"][-1]["to"], f)}
    if len(h["parts"]) == 1 and abs(h["parts"][0]["d1"] - h["parts"][0]["d2"]) < G.TOL:
        out["diameter"] = _n(h["parts"][0]["d1"], f)
    else:
        out["parts"] = [{"diameter": _n(p["d1"], f), **({"to_diameter": _n(p["d2"], f)}
                                                        if abs(p["d1"] - p["d2"]) > G.TOL else {}),
                         "from": _n(p["from"], f), "to": _n(p["to"], f)} for p in h["parts"]]
    return out


def _group_holes(holes: list[dict], f: float) -> list[dict]:
    out: list[dict] = []
    for h in (_hole_out(x, f) for x in holes):
        rest = {k: v for k, v in h.items() if k != "at"}
        same = next((o for o in out if {k: v for k, v in o.items() if k not in ("at", "count")} == rest), None)
        if same:
            same["at"].append(h["at"])
            same["count"] += 1
        else:
            out.append({"count": 1, **rest, "at": [h["at"]]})
    return out


def _face_out(d: dict, f: float) -> dict:
    out = {"kind": d["kind"], "area": round(d["area"] / f / f, 4), "point": _n(d["pt"], f),
           "normal": [round(v, 5) + 0.0 for v in d["n"]]}
    if d["kind"] in ("cylinder", "torus", "sphere"):
        out["radius"] = _n(d["r"], f)
        out["center"] = _n(d["base"], f)
    if d["kind"] in ("cylinder", "cone", "torus"):
        out["axis"] = [round(v, 5) + 0.0 for v in d["axis"]]
        out["outer"] = G.radial(d) > 0
    if d["kind"] == "torus":
        out["round_radius"] = _n(d["r2"], f)
    if d["kind"] == "cone":
        out["half_angle_deg"] = round(d["r2"], 4)
    return out


def _axis_text(r: dict) -> Any:
    if r["plane"] is None:
        return {"direction": [round(v, 6) + 0.0 for v in r["frame"][2]],
                "sketch_x": [round(v, 6) + 0.0 for v in r["frame"][0]],
                "sketch_y": [round(v, 6) + 0.0 for v in r["frame"][1]], "tilted": True}
    return {"top": "+Z (sketch plane top)", "front": "-Y (sketch plane front)", "right": "+X (sketch plane right)"}[r["plane"]]


def read_shape(doc: Any, body: str | None = None, units: str = "mm", piece: int | None = None, faces: bool = False,
               new_name: str | None = None, to_origin: bool = False) -> dict:
    f = _factor(units)
    name, b = find_body(doc, body)
    fcs, edges = extract(b)
    lo, hi = part.body_range(b)
    volume = part.body_volume(b) * 1e9
    pieces = G.split_pieces(fcs, edges)
    groups = G.group_identical(pieces, edges)
    kinds: dict[str, int] = {}
    for d in fcs:
        kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
    out: dict[str, Any] = {
        "document": doc.FullName, "body": name, "units": units, "size": _n([(q - p) * 1000 for p, q in zip(lo, hi)], f),
        "min": _n(_mm(lo), f), "max": _n(_mm(hi), f), f"volume_{units}3": round(volume / f ** 3, 4), "faces": kinds,
        "pieces": len(pieces)}
    if piece is not None:
        if not 1 <= piece <= len(groups):
            raise ValueError(f"piece must be 1 to {len(groups)} (the different pieces of the body).")
        groups = [groups[piece - 1]]
    # one piece = the body's own volume; several = one shared check at the end
    alone = len(pieces) == 1
    readings = [G.best_reading(g["faces"], edges, volume if alone else None) for g in groups]
    total = sum(r["volume"] * len(g["at"]) for r, g in zip(readings, groups))
    approx = any(r["approx"] for r in readings)
    pct = 100 * total / volume if volume and piece is None else None
    good = pct is None or abs(pct - 100) < (1.0 if approx else 0.01)
    out["shapes"] = []
    steps: list[dict] = []
    missing: list[str] = [] if good else [f"the reading explains {pct:.3f} % of the body's volume"]
    names: list[str] = []
    base_name = (new_name or name).strip()
    for k, (g, r) in enumerate(zip(groups, readings), start=1):
        s: dict[str, Any] = {"axis": _axis_text(r), "layers": [_layer_out(x, f) for x in r["layers"][:30]]}
        if len(groups) > 1 or len(g["at"]) > 1:
            s = {"piece": k, "count": len(g["at"]), "min": _n(g["box"][0], f),
                 "size": _n(G.sub(g["box"][1], g["box"][0]), f), **s}
            if len(g["at"]) > 1:
                s["copies_moved_by"] = _n(g["at"][1:], f)
        if len(r["layers"]) > 30:
            s["layers_not_shown"] = len(r["layers"]) - 30
        if r["holes"]:
            s["holes"] = _group_holes(r["holes"], f)
        if r["unresolved"]:
            ids = {i for x in r["unresolved"] for i in x["faces"]}
            s["not_understood"] = [_face_out(d, f) for d in g["faces"] if d["id"] in ids and
                                   not (d["kind"] == "plane" and max(map(abs, d["n"])) > 1 - 1e-9)][:15]
        out["shapes"].append(s)
        origin = [-(g["box"][0][0] + g["box"][1][0]) / 2, -(g["box"][0][1] + g["box"][1][1]) / 2, -g["box"][0][2]]
        spots = [origin] if to_origin else g["at"]
        if to_origin and k > 1:
            continue
        for at in spots:
            nm = base_name if not names else f"{base_name} PIECE {len(names) + 1}"
            st, why = G.build_steps_for(r, nm, at)
            shift = len(steps)
            for x in st:
                steps.append({kk: _shift_refs(v, shift) for kk, v in x.items()})
            if st:
                names.append(nm)
            missing += [w for w in why if w not in missing]
    if len(names) > 1:
        steps.append({"tool": "union", "bodies": names})
    if pct is not None:
        out["explained_volume_pct"] = round(pct, 3)
    if faces:
        out["face_list"] = [_face_out(d, f) for d in fcs[:200]]
    rb: dict[str, Any] = {"complete": not missing and bool(steps), "steps": len(steps)}
    if missing:
        rb["left_out"] = missing
    if steps:
        path = unique_scratch_path("shapes", base_name, ".json")
        path.write_text(json.dumps({"units": "mm", "steps": steps}, indent=1), encoding="utf-8")
        rb["steps_file"] = str(path)
        rb["next"] = ("build_steps(document=<part to build in>, steps_file=..., units=\"mm\"), then "
                      "compare_shapes with this body.")
        if to_origin and (len(groups) > 1 or len(groups[0]["at"]) > 1):
            rb["note"] = "to_origin: the steps make ONE piece (the first), standing on z = 0, centred on x = y = 0."
    out["rebuild"] = rb
    return out


def _shift_refs(v: Any, by: int) -> Any:
    if isinstance(v, list):
        return [_shift_refs(x, by) for x in v]
    if isinstance(v, str) and v.startswith("$") and "." in v:
        n, rest = v[1:].split(".", 1)
        return f"${int(n) + by}.{rest}" if n.isdigit() else v
    return v


# ---- compare --------------------------------------------------------------------
def _side(doc: Any, body: str | None, piece: int | None) -> dict:
    name, b = find_body(doc, body)
    fcs, edges = extract(b)
    pieces = G.split_pieces(fcs, edges)
    lo, hi = part.body_range(b)
    box, vol = ([v * 1000 for v in lo], [v * 1000 for v in hi]), part.body_volume(b) * 1e9
    if piece is not None:
        groups = G.group_identical(pieces, edges)
        if not 1 <= piece <= len(groups):
            raise ValueError(f"'{name}' has {len(groups)} different pieces; piece {piece} doesn't exist.")
        fcs, box = groups[piece - 1]["faces"], groups[piece - 1]["box"]
        vol = vol if len(pieces) == 1 else vol / len(pieces) if len(groups) == 1 else None
    return {"name": name, "document": doc.FullName, "faces": fcs, "box": box, "volume": vol}


def _surface_out(s: dict, f: float, back: Any = None) -> dict:
    at = s["at"] if back is None else back(s["at"])
    out = {"kind": s["kind"], "at": _n(at, f), "area": round(s["area"] / f / f, 4)}
    if s["kind"] == "plane":
        out["normal"] = [round(v, 4) + 0.0 for v in s["key"][:3]]
    elif s["kind"] == "cone":
        out["half_angle_deg"] = round(s["size"][0], 4)
    elif s["size"]:
        out["radius" if s["kind"] != "torus" else "radius_and_round"] = \
            _n(s["size"][0], f) if s["kind"] != "torus" else _n(s["size"], f)
        out["outer"] = s["outer"]
    return out


def compare_shapes(doc_a: Any, body_a: str | None, doc_b: Any, body_b: str | None, units: str = "mm",
                   piece_a: int | None = None, piece_b: int | None = None, tolerance: float | None = None) -> dict:
    f = _factor(units)
    tol = 0.01 if tolerance is None else float(tolerance) * f
    if not 0 < tol <= 5:
        raise ValueError("tolerance must be above 0 and at most 5 mm.")
    a, b = _side(doc_a, body_a, piece_a), _side(doc_b, body_b, piece_b)
    r = G.compare(a, b, tol)
    dims = [[_n(v, f) for v in G.sub(x["box"][1], x["box"][0])] for x in (a, b)]
    out: dict[str, Any] = {"a": {"document": a["document"], "body": a["name"], "size": dims[0]},
                           "b": {"document": b["document"], "body": b["name"], "size": dims[1]}, "units": units}
    for k, x in (("a", a), ("b", b)):
        if x["volume"] is not None:
            out[k][f"volume_{units}3"] = round(x["volume"] / f ** 3, 5)
    if r is None:
        return {**out, "same": False, "result": "different overall size", "size_difference_b_minus_a":
                [round(q - p, 4) for p, q in zip(*dims)]}
    same = r["bad"] == 0
    mirrored = r["det"] < 0
    out["same"] = same and not mirrored
    out["result"] = ("identical" if r["plain"] else "identical, but mirrored (opposite hand)" if mirrored
                     else "identical, but turned") if same else "different"
    out["surfaces"] = {"a": r["surfaces_a"], "b": r["surfaces_b"], "matched": r["matched"]}
    out["b_moved_by"] = _n(r["shift"], f) if r["plain"] else None
    if not r["plain"]:
        out["turn_rows"] = r["turn"]
    if not same:
        def back(p: Any) -> list[float]:                 # b's coordinates -> where it would be on a
            return [sum(r["turn"][i][j] * (p[i] - r["shift"][i]) for i in range(3)) for j in range(3)]
        out["only_in_a"] = [_surface_out(s, f, back) for s in r["only_a"][:12]]
        out["only_in_b"] = [_surface_out(s, f, back) for s in r["only_b"][:12]]
        out["other_area"] = [{**_surface_out(s, f, back), "area_b": round(o["area"] / f / f, 4)} for s, o in r["area"][:12]]
        out["note"] = "Positions are on body a; b was lined up by its box (min corner)."
    return out
