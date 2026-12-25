"""How was a piece made? The best reading of a solid, features from ANY side included (pure geometry, unit tested; mm).

solids() sorts a body's shells into loose pieces and the closed hollows inside them. peel() takes off what shows as an
INNER loop on a flat face - a pocket, slot, window, stepped recess or raised pad - each as a closed solid of its own (its
mouth becomes a flat lid). What is left and every feature is then a simple solid, read by shape_geom (layers along an
axis: outlines, turned profiles, tapers, holes), shape_lathe (turned all over) or shape_cuts (a straight stock with
cuts). read() tries a piece as it is, without its cutouts, and without its pads too, and keeps the reading that explains
it with the fewest steps.

A reading = {"bases": [solid, ...], "features": [{"mode": "cut" | "add", "kind", "solid", "through"}], "volume",
"approx", "complete", "explained_pct", "obstacles": [face ids nothing explains]}.
A solid = a shape_geom reading, or {"stock", "cuts", "holes", ...} from shape_cuts; both with plane, frame, obstacles."""
from __future__ import annotations

import math
from typing import Any

from . import nurbs, shape_cuts
from . import shape_geom as G
from . import shape_lathe, shape_pipe
from .shape_geom import FRAMES, add, cross, dot, parallel, sub, unit


MOST_SKINS = 12     # a plain block is tried up to this many free-form faces


# ---- shells -------------------------------------------------------------------
def _signed_volume(shell: list[dict]) -> float:
    """Rough volume; its SIGN says whether the faces look out of a solid (+) or into a hollow (-)."""
    c, v = shell[0]["pt"], 0.0
    for f in shell:
        s = G.on_face(f) or f["samples"] or [(f["pt"], f["n"])]
        h = dot(sub(f["pt"], c), f["n"]) if f["kind"] == "plane" else sum(dot(sub(p, c), n) for p, n in s) / len(s)
        v += f["area"] * h / 3
    return v


def turned_out(faces: list[dict]) -> list[dict]:
    """The faces with their normals the other way round (a hollow as a solid)."""
    neg = lambda v: [-x for x in v]                                                                     # noqa: E731
    return [dict(f, n=neg(f["n"]), samples=[(p, neg(n)) for p, n in f["samples"]]) for f in faces]


def solids(faces: list[dict], edges: dict[int, dict]) -> list[dict]:
    """Loose pieces of a body: [{"faces": outer shell, "hollows": [inner shell as a solid, ...], "box"}]."""
    shells = [(s, G.piece_box(s, edges), _signed_volume(s)) for s in G.split_pieces(faces, edges)]
    out = [{"faces": s, "hollows": [], "box": box} for s, box, v in shells if v >= 0]
    for s, box, v in shells:
        if v >= 0:
            continue
        host = [p for p in out if all(a <= x + G.TOL and y <= b + G.TOL
                                      for a, x, y, b in zip(p["box"][0], box[0], box[1], p["box"][1]))]
        if host:
            min(host, key=lambda p: math.dist(*p["box"]))["hollows"].append(turned_out(s))
        else:
            out.append({"faces": s, "hollows": [], "box": box})
    return out


def tidy(faces: list[dict]) -> list[dict]:
    """A free-form face that is really a piece of a ball (both curvatures the same everywhere) as a sphere; every B-spline
    in the standard form."""
    out = []
    for f in faces:
        if f.get("nurbs"):
            f = dict(f, nurbs=nurbs.clamp(f["nurbs"]))
        r, s = f.get("round"), f["samples"]
        if f["kind"] == "other" and r and len(s) > 3:
            for k in (r, -r):
                cs = [add(p, n, -k) for p, n in s]
                c = [sum(v) / len(cs) for v in zip(*cs)]
                if max(math.dist(c, q) for q in cs) < 1e-3 + 1e-4 * abs(r):
                    f = dict(f, kind="sphere", base=c, axis=[0.0, 0.0, 1.0], r=abs(r), sweep=0.0)
                    break
        out.append(f)
    return out


# ---- loops --------------------------------------------------------------------
def inner_loops(f: dict) -> list[list[int]]:
    """Edge ids of every inner loop of a flat face."""
    return [lp["edges"] for lp in f.get("loops", []) if not lp["outer"]] if f["kind"] == "plane" else []


def loop_points(loop: list[int], edges: dict[int, dict]) -> list[list[float]]:
    """The loop as one closed polyline (its edges put in order, end to end)."""
    left = [edges[e]["pts"] for e in loop]
    out = [list(p) for p in left.pop(0)]
    while left:
        end = out[-1]
        k = min(range(len(left)), key=lambda i: min(math.dist(end, left[i][0]), math.dist(end, left[i][-1])))
        pts = left.pop(k)
        out += [list(p) for p in (pts if math.dist(end, pts[0]) <= math.dist(end, pts[-1]) else pts[::-1])[1:]]
    return out


def loop_area(loop: list[int], edges: dict[int, dict]) -> float:
    pts = loop_points(loop, edges)
    s = [0.0, 0.0, 0.0]
    for p, q in zip(pts, pts[1:] + pts[:1]):
        s = add(s, cross(sub(p, pts[0]), sub(q, pts[0])))
    return math.sqrt(dot(s, s)) / 2


# ---- taking features off ------------------------------------------------------
def _behind(fid: int, loop: list[int], faces: dict[int, dict], edges: dict[int, dict],
            mouths: dict[int, tuple[int, int]]) -> tuple[set[int], set[tuple[int, int]]] | None:
    """Faces behind a loop of face fid and all the mouths they open into; None = the loop doesn't close them off."""
    ids: set[int] = set()
    exits: set[tuple[int, int]] = set()
    stack = [h for e in loop for h in edges[e]["faces"] if h != fid]
    while stack:
        g = stack.pop()
        if g in ids:
            continue
        if g == fid:
            return None
        ids.add(g)
        for e in faces[g]["edges"]:
            m = mouths.get(e)
            if m and m[0] != g:
                exits.add(m)
            else:
                stack += [h for h in edges[e]["faces"] if h != g]
    return (ids, exits) if not any(m[0] in ids for m in exits) else None


def _candidates(faces: dict[int, dict], edges: dict[int, dict], modes: tuple[str, ...]) -> list[tuple]:
    mouths = {e: (f["id"], i) for f in faces.values() for i, lp in enumerate(inner_loops(f)) for e in lp}
    out = []
    for f in faces.values():
        for i, loop in enumerate(inner_loops(f)):
            got = _behind(f["id"], loop, faces, edges, mouths)
            if got is None:
                continue
            ids, exits = got
            side = [dot(sub(p, f["pt"]), f["n"]) for g in {h for e in loop for h in edges[e]["faces"] if h != f["id"]}
                    for p in shape_cuts.points_of(faces[g], edges)]
            mode = "add" if max(side) > -min(side) else "cut"
            if mode in modes and len(ids) < len(faces) - len({m[0] for m in exits}):
                out.append((len(ids), mode, f["id"], ids, exits))
    return out


def peel(piece: list[dict], edges: dict[int, dict], modes: tuple[str, ...] = ("cut", "add")
         ) -> tuple[list[dict], dict[int, dict], list[dict]]:
    """(what is left, its edges, features): smallest first, so a hole in a pocket's floor goes before the pocket.
    feature = {mode, faces, edges (a closed solid; a cut's normals turned round), n (out of the mouth), mouths}."""
    faces = {f["id"]: f for f in piece}
    es = dict(edges)
    out: list[dict] = []
    lid = -1
    while True:
        cands = _candidates(faces, es, modes)
        if not cands:
            return list(faces.values()), es, out
        _, mode, fid, ids, exits = min(cands, key=lambda c: (c[0], c[2]))
        solid_faces = [faces[g] for g in sorted(ids)]
        solid_faces = turned_out(solid_faces) if mode == "cut" else [dict(f) for f in solid_faces]
        own = {e: dict(es[e], faces=list(es[e]["faces"])) for f in solid_faces for e in f["edges"]}
        for gid in {m[0] for m in exits}:
            g = faces[gid]
            loops = inner_loops(g)
            gone = [loops[i] for k, i in exits if k == gid]
            for loop in gone:
                area = loop_area(loop, es)
                n = list(g["n"]) if mode == "cut" else [-v for v in g["n"]]
                solid_faces.append({"id": lid, "kind": "plane", "area": area, "pt": list(es[loop[0]]["pts"][0]),
                                    "n": n, "edges": list(loop), "samples": [], "sweep": 0.0})
                for e in loop:
                    own[e]["faces"] = [lid if h == gid else h for h in own[e]["faces"]]
                lid -= 1
                g = dict(g, area=g["area"] + area)
            drop = {e for loop in gone for e in loop}
            g["edges"] = [e for e in g["edges"] if e not in drop]
            g["loops"] = [lp for lp in g["loops"] if not drop & set(lp["edges"])]
            faces[gid] = g
        n = faces[fid]["n"]
        for g in ids:
            del faces[g]
        out.append({"mode": mode, "faces": solid_faces, "edges": own, "n": list(n), "mouths": len(exits)})


# ---- reading ------------------------------------------------------------------
def solid(piece: list[dict], edges: dict[int, dict], volume: float | None = None, prefer: Any = None) -> dict:
    """The simplest reading of one closed solid: layers along an axis, or a straight stock with cuts."""
    best = G.best_reading(piece, edges, volume, prefer)
    best["obstacles"] = sorted({i for x in best["unresolved"] for i in x["faces"]})
    if best["complete"]:
        return best
    top = (True, len(best["obstacles"]) or 1, best["steps"])
    frames = G.candidate_frames(piece)
    for plane, fr in frames:
        r = shape_lathe.read(piece, edges, plane, fr, volume)
        if r and r["complete"]:
            return {**r, "obstacles": []}
    for block in (False, True):                              # a plain block only when nothing else explains every face
        if block:
            if not top[0] or not 0 < sum(bool(f.get("nurbs")) for f in piece) <= MOST_SKINS:
                break
            frames = [max(frames, key=lambda c: _end_area(piece, edges, c[1][2]))]
        for plane, fr in frames:
            r = shape_cuts.read(piece, edges, fr, block)
            if r is None:
                continue
            rank = (bool(r["open"]), len(r["open"]), r["steps"])
            if rank < top:
                top = rank
                best = {**r, "plane": plane, "frame": fr, "obstacles": r["open"], "complete": not r["open"]}
    if "stock" in best:
        best["volume"] = shape_cuts.volume(best)
        best["explained_pct"] = pct = 100 * best["volume"] / volume if volume else None
        best["skins"] = any(c["op"] == "skin" for c in best["cuts"])
        best["complete"] = best["complete"] and (not volume or abs(pct - 100) < 2.0 or (best["skins"] and pct > 98))
        best["sampled"] = True
    return best


def _end_area(piece: list[dict], edges: dict[int, dict], w: Any) -> float:
    """Area of the flat faces that close the piece at its ends along w."""
    t = [dot(p, w) for f in piece for p in shape_cuts.points_of(f, edges)]
    return sum(f["area"] for f in piece if f["kind"] == "plane" and parallel(f["n"], w) and
               min(dot(f["pt"], w) - min(t), max(t) - dot(f["pt"], w)) < G.TOL)


def _count(r: dict) -> int:
    return r["steps"] + (len(r["layers"]) if "layers" in r else 0) + len(r["holes"])


def read(piece: list[dict], edges: dict[int, dict], volume: float | None, hollows: list[list[dict]] = ()) -> dict:
    """The reading of one piece (module docstring)."""
    piece = tidy(piece)
    pipe = shape_pipe.read(piece, edges) if not hollows else None
    if pipe and (not volume or abs(100 * pipe["volume"] / volume - 100) < 0.1):
        pct = 100 * pipe["volume"] / volume if volume else None
        return {"bases": [pipe], "features": [], "volume": pipe["volume"], "approx": False, "explained_pct": pct,
                "complete": True, "obstacles": [], "rank": (False,)}
    inner = [{"mode": "cut", "through": False, "kind": "hollow", "solid": solid(h, edges)} for h in hollows]
    best = None
    for modes in ((), ("cut",), ("cut", "add")):
        rest, es, feats = peel(piece, edges, modes) if modes else (piece, edges, [])
        if modes and not feats:
            continue
        alone = volume if not feats and not hollows else None
        bases = [solid(p, es, alone) for p in G.split_pieces(rest, es)]
        # put back in the opposite order: a pad on a pocket's floor came off before the pocket; closed hollows last
        features = [{"mode": f["mode"], "through": f["mouths"] > 1, "kind": "cutout" if f["mode"] == "cut" else "pad",
                     "solid": solid(f["faces"], f["edges"], None, prefer=f["n"])} for f in reversed(feats)] + inner
        parts = bases + [f["solid"] for f in features]
        total = sum(b["volume"] for b in bases) + \
            sum((1 if f["mode"] == "add" else -1) * f["solid"]["volume"] for f in features)
        pct = 100 * total / volume if volume else None
        off = abs(pct - 100) if pct is not None else 0.0
        approx = any(p["approx"] for p in parts)
        limit = 2.0 if any(p.get("sampled") for p in parts) else 1.0 if approx else 0.01
        if pct and pct > 100 and any(p.get("skins") for p in bases):
            off = 0.0                                        # what a free-form cut takes away is not counted
        done = bool(bases) and all(p["complete"] for p in parts) and off < limit
        obstacles = sorted({i for p in parts for i in p["obstacles"]})
        r = {"bases": bases, "features": features, "volume": total, "approx": approx or limit == 2.0,
             "explained_pct": pct, "complete": done, "obstacles": obstacles,
             "rank": (not done, len(obstacles), 0.0 if off < limit else round(min(off, 100.0), 1), approx,
                      sum(map(_count, parts)) + len(features))}
        if best is None or r["rank"] < best["rank"]:
            best = r
    return best


# ---- build steps --------------------------------------------------------------
def _refs(v: Any, by: int) -> Any:
    if isinstance(v, list):
        return [_refs(x, by) for x in v]
    if isinstance(v, str) and v.startswith("$") and "." in v and v[1:].split(".", 1)[0].isdigit():
        n, rest = v[1:].split(".", 1)
        return f"${int(n) + by}.{rest}"
    return v


def append(steps: list[dict], more: list[dict]) -> None:
    """Add steps whose "$n" references count from their own start."""
    by = len(steps)
    steps += [{k: _refs(v, by) for k, v in s.items()} for s in more]


def _outline(lp: dict, turn: float, at: Any) -> dict:
    """An outline drawn in other sketch axes: at(x, y) -> [x', y'], turn = +1 | -1 (mirrored axes flip the arcs)."""
    def pt(p: Any) -> list[float]:
        return [*at(p[0], p[1]), *([p[2] * turn] if len(p) > 2 else [])]
    out = {**lp, "pts": [pt(p) for p in lp["pts"]]}
    if lp.get("exact"):
        out["exact"] = {"points": [pt(p) for p in lp["exact"]["points"]],
                        "splines": [{**c, "poles": [at(*p[:2]) for p in c["poles"]]} for c in lp["exact"]["splines"]]}
    return out


def sketch_steps(lp: dict, a: Any, b: Any, d: Any, t: float, move: Any) -> tuple[list[dict], float]:
    """(steps that draw the outline x*a + y*b + t*d + move, +1 | -1 = d runs along the sketch's normal or against it):
    on a default plane when d is a model direction, else on a plane of its own."""
    for plane, (u, v, n) in FRAMES.items():
        if parallel(d, n):
            au, av, bu, bv = dot(a, u), dot(a, v), dot(b, u), dot(b, v)
            turn = 1.0 if au * bv - av * bu > 0 else -1.0
            mu, mv = dot(move, u), dot(move, v)
            lp = _outline(lp, turn, lambda x, y: [x * au + y * bu + mu, x * av + y * bv + mv])
            return [G._sketch(plane, dot(d, n) * t + dot(move, n), lp)], 1.0 if dot(d, n) > 0 else -1.0
    xs, ys = [p[0] for p in lp["pts"]], [p[1] for p in lp["pts"]]
    x0, y0 = round((min(xs) + max(xs)) / 2, 3), round((min(ys) + max(ys)) / 2, 3)
    o = add(add(add(move, a, x0), b, y0), d, t)
    s = G._sketch("$1.plane_id", 0.0, _outline(lp, 1.0, lambda x, y: [x - x0, y - y0]))
    s.pop("offset")
    return [G._free_plane(o, d, a), s], 1.0


def _size(st: dict) -> float:
    pts = [p for lp in st["loops"] for p in lp["pts"]]
    return math.hypot(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts),
                      st["to"] - st["from"])


def _trim_steps(pt: Any, n: Any, size: float, name: str) -> list[dict]:
    """Everything beyond a flat cut goes: a big square on the cut's plane, cut outward."""
    k = round(size + 10.0, 3)
    side = unit(cross(n, (0, 0, 1) if abs(n[2]) < 0.9 else (1, 0, 0)))
    return [G._free_plane(pt, n, side),
            {"tool": "sketch_from_points", "plane": "$1.plane_id", "points": [[-k, -k], [k, -k], [k, k], [-k, k]]},
            {"tool": "extrude", "profile_id": "$2.profile_id", "mode": "cut", "distance": k, "cut_bodies": [name]}]


def solid_steps(r: dict, name: str, move: Any) -> tuple[list[dict], list[str]]:
    """Steps that make one solid as ONE body called `name`."""
    if "pipe" in r:
        return shape_pipe.steps_for(r, name, move), []
    if "layers" in r:
        return G.build_steps_for(r, name, move)
    (u, v, w), st = r["frame"], r["stock"]
    steps: list[dict] = [{"tool": "add_body", "name": name}]
    missing: list[str] = []
    past = shape_cuts.CROWN if any(c["op"] == "skin" for c in r["cuts"]) else shape_cuts.PAST
    lo, hi = st["from"] - (0 if st["square"][0] else past), st["to"] + (0 if st["square"][1] else past)
    for i, lp in enumerate(sorted(st["loops"], key=lambda q: -q["area"])):
        s, way = sketch_steps(lp, u, v, w, lo, move)
        append(steps, s)
        e = {"tool": "extrude", "profile_id": f"${len(steps)}.profile_id", "distance": round(hi - lo, 6)}
        if way < 0:
            e["direction"] = "reverse"
        steps.append({**e, "mode": "add", **({"body": name} if i else {})} if lp["area"] > 0 else {**e, "mode": "cut", "cut_bodies": [name]})
        if lp.get("free") == "mixed" and not lp.get("exact"):
            missing.append("a free curve joined to lines is approximated by short straight lines")
    model = lambda q: [q[0] * u[i] + q[1] * v[i] + q[2] * w[i] for i in range(3)]                       # noqa: E731
    for c in sorted(r["cuts"], key=lambda c: c["op"] == "cut" and not c["through"]):
        if c["op"] == "trim":
            append(steps, _trim_steps(add(model(c["pt"]), move), model(c["n"]), _size(st), name))
        elif c["op"] == "round":
            steps += G.revolve_steps(add(model(c["base"]), move), model(c["axis"]), model(c["u"]), c["profile"], len(steps))
            steps[-1].update(mode="cut", cut_bodies=[name])
        elif c["op"] == "skin":
            g = c["nurbs"]
            steps.append({"tool": "spline_surface", "order_u": g["ou"], "order_v": g["ov"], "count_u": g["nu"], "count_v": g["nv"],
                          "poles": [[round(q, 9) for q in add(model(p), move)] for p in g["poles"]], "knots_u": g["ku"],
                          "knots_v": g["kv"], "weights": g["w"], "extend": c["reach"]})
            steps.append({"tool": "cut_with_surface", "body": name, "surface": f"${len(steps)}.surface_id",
                          "remove_toward": [round(q, 6) for q in model(c["n"])]})
        else:
            s, way = sketch_steps(c["lp"], model(c["a"]), model(c["b"]), model(c["d"]), c["from"], move)
            append(steps, s)
            steps.append({"tool": "extrude", "profile_id": f"${len(steps)}.profile_id", "mode": "cut",
                          "distance": round(c["to"] - c["from"], 6), "direction": "normal" if way > 0 else "reverse",
                          "cut_bodies": [name]})
    for h in r["holes"]:
        steps += G.hole_steps(h, name, move, len(steps))
    return steps, missing


def _direct(r: dict, mode: str, name: str, move: Any) -> list[dict] | None:
    """A feature made straight on the body (sketch + extrude, or revolve); None = it needs a body of its own."""
    if "layers" not in r or r["holes"] or any(
            x.get("rounds") or x.get("bevels") or x["type"] not in ("straight", "turned") or
            (x["type"] == "straight" and len(x["loops"]) != 1) for x in r["layers"]):
        return None
    st, missing = G.build_steps_for(r, name, move)
    if missing:
        return None
    out: list[dict] = []
    at: dict[int, int] = {}
    for i, s in enumerate(st, 1):
        if s["tool"] in ("add_body", "union"):
            continue
        s = {k: f"${at[int(v[1:].split('.')[0])]}.{v.split('.')[1]}" if isinstance(v, str) and v.startswith("$") else v
             for k, v in s.items()}
        if s["tool"] in ("extrude", "revolve"):
            s["mode"] = mode
            s.update({"body": name} if mode == "add" else {"cut_bodies": [name]})
        out.append(s)
        at[i] = len(out)
    return out


def steps_for(r: dict, name: str, move: Any = (0.0, 0.0, 0.0)) -> tuple[list[dict], list[str]]:
    """(steps for build_steps in mm, what they leave out): ONE body called `name` at the original place + move."""
    steps: list[dict] = []
    missing: list[str] = []
    names = [name if i == 0 else f"{name} PART {chr(65 + i)}" for i in range(len(r["bases"]))]
    for b, nm in zip(r["bases"], names):
        st, why = solid_steps(b, nm, move)
        append(steps, st)
        missing += why
    k = 0
    for f in r["features"]:
        if f["mode"] == "cut" and len(names) > 1:
            steps.append({"tool": "union", "bodies": list(names)})
            names = [name]
        st = _direct(f["solid"], f["mode"], name, move) if len(names) == 1 and f["kind"] != "hollow" else None
        if st is None:
            k += 1
            tool = f"{name} TOOL {k}"
            st, why = solid_steps(f["solid"], tool, move)
            missing += why
            if f["mode"] == "add":
                names.append(tool)
            else:
                st.append({"tool": "subtract", "targets": [name], "tools": [tool], "keep_tools": False})
        append(steps, st)
    if len(names) > 1:
        steps.append({"tool": "union", "bodies": list(names)})
    return steps, list(dict.fromkeys(missing))
