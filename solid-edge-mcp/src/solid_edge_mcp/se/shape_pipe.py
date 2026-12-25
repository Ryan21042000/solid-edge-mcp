"""Bent rods, wires and tubes: one round section run along straight lines and bends, in any direction, open or closed
(pure geometry, no Solid Edge, unit tested; mm).

read() follows the faces ring by ring: every cylinder = a straight run, every torus = a bend. The steps make each run as a
body of its own (a circle extruded, a circle turned part of the way round) and join them; a tube's bore is made the same
way and subtracted, so the bends keep their exact radius and the place where they start."""
from __future__ import annotations

import math
from typing import Any

from . import shape_geom as G
from .shape_geom import TOL, add, cross, dot, parallel, sub, unit

NEAR = 0.02


def _groups(faces: list[dict]) -> list[list[dict]]:
    """Faces of one surface together (a round face often comes as two halves)."""
    out: list[list[dict]] = []
    for f in faces:
        for g in out:
            h = g[0]
            if f["kind"] == h["kind"] and G.coaxial(h, f) and abs(f["r"] - h["r"]) < TOL and set(
                    e for x in g for e in x["edges"]) & set(f["edges"]) and \
                    (f["kind"] != "torus" or math.dist(f["base"], h["base"]) < TOL):
                g.append(f)
                break
        else:
            out.append([f])
    return out


def _rings(g: list[dict], edges: dict[int, dict]) -> list[dict]:
    """The circles that end a run: [{"c", "axis", "r"}]; edges inside the run (seams between two halves) don't count."""
    own = {f["id"] for f in g}
    out: list[dict] = []
    for e in {k for f in g for k in f["edges"]}:
        x = edges[e]
        if set(x["faces"]) <= own:
            continue
        if x["kind"] != "circle":
            return []
        if not any(math.dist(x["center"], o["c"]) < NEAR for o in out):
            out.append({"c": list(x["center"]), "axis": list(x["axis"]), "r": x["r"]})
    return out


def _runs(faces: list[dict], edges: dict[int, dict]) -> tuple[list[dict], bool] | None:
    """(runs in order, closed?) of one skin; None = it is no pipe."""
    r = {round(f["r"] if f["kind"] == "cylinder" else f["r2"], 3) for f in faces}
    if len(r) != 1:
        return None
    rad = faces[0]["r"] if faces[0]["kind"] == "cylinder" else faces[0]["r2"]
    left = []
    groups = _groups(faces)
    if len(groups) == 1 and groups[0][0]["kind"] == "torus" and not _rings(groups[0], edges):
        f = groups[0][0]                                 # a whole ring: one bend of 360 degrees
        if f["r"] <= f["r2"]:
            return None
        u = unit(cross(f["axis"], (1, 0, 0) if abs(f["axis"][0]) < 0.9 else (0, 1, 0)))
        a = add(f["base"], u, f["r"])
        return [{"kind": "bend", "a": a, "b": a, "center": list(f["base"]), "axis": list(f["axis"]), "radius": f["r"],
                 "angle": 2 * math.pi, "mid": u, "ids": [x["id"] for x in groups[0]]}], True
    for g in groups:
        rings = _rings(g, edges)
        if len(rings) != 2 or any(abs(o["r"] - rad) > NEAR for o in rings):
            return None
        f = g[0]
        run: dict[str, Any] = {"kind": "line" if f["kind"] == "cylinder" else "bend", "a": rings[0]["c"], "b": rings[1]["c"],
                               "ids": [x["id"] for x in g]}
        if run["kind"] == "bend":
            if f["r"] <= f["r2"]:
                return None
            u, v = unit(sub(run["a"], f["base"])), unit(sub(run["b"], f["base"]))
            short = math.atan2(math.sqrt(dot(cross(u, v), cross(u, v))), dot(u, v))
            mid = sub(f["pt"], f["base"])
            mid = add(mid, f["axis"], -dot(mid, f["axis"]))
            bis = add(u, v)
            wide = dot(bis, bis) > 1e-9 and dot(mid, bis) < 0      # the bend goes the long way round
            run.update(center=list(f["base"]), axis=list(f["axis"]), radius=f["r"], angle=2 * math.pi - short if wide else short,
                       mid=unit(mid))
        left.append(run)
    if not left:
        return None
    ends = [p for run in left for p in (run["a"], run["b"])]
    lone = [p for i, p in enumerate(ends) if not any(j != i and math.dist(p, q) < NEAR for j, q in enumerate(ends))]
    if len(lone) not in (0, 2):
        return None
    at, first = (lone[0], None) if lone else (left[0]["a"], left[0])
    out = []
    while left:
        run = first or next((x for x in left if min(math.dist(x["a"], at), math.dist(x["b"], at)) < NEAR), None)
        first = None
        if run is None:
            return None
        left.remove(run)
        if math.dist(run["a"], at) > NEAR:
            run = {**run, "a": run["b"], "b": run["a"]}
        out.append(run)
        at = run["b"]
    return out, not lone


def _length(runs: list[dict]) -> float:
    return sum(math.dist(x["a"], x["b"]) if x["kind"] == "line" else x["radius"] * x["angle"] for x in runs)


def read(piece: list[dict], edges: dict[int, dict]) -> dict | None:
    """{"pipe": runs, "d", "d_in", "closed", "length", "volume", ...}; None = not a bent rod or tube."""
    skin = [f for f in piece if f["kind"] in ("cylinder", "torus")]
    caps = [f for f in piece if f["kind"] == "plane"]
    if len(skin) + len(caps) != len(piece) or not any(f["kind"] == "torus" for f in skin) or len(caps) not in (0, 2):
        return None

    def out(f: dict) -> bool:
        if f["kind"] == "cylinder":
            return G.radial(f) > 0
        d = sub(f["pt"], f["base"])
        flat = add(d, f["axis"], -dot(d, f["axis"]))
        return dot(sub(d, [v * f["r"] for v in unit(flat)]), f["n"]) > 0
    outer, inner = [f for f in skin if out(f)], [f for f in skin if not out(f)]
    if not outer:
        return None
    got = _runs(outer, edges)
    bore = _runs(inner, edges) if inner else None
    if not got or (inner and not bore):
        return None
    runs, closed = got
    if closed == bool(caps):
        return None
    d = 2 * (outer[0]["r"] if outer[0]["kind"] == "cylinder" else outer[0]["r2"])
    d_in = 2 * (inner[0]["r"] if inner[0]["kind"] == "cylinder" else inner[0]["r2"]) if inner else 0.0
    if bore:                                             # the bore must follow the same line
        ends = [x["a"] for x in runs] + [runs[-1]["b"]]
        if len(bore[0]) != len(runs) or bore[1] != closed or any(
                min(math.dist(x["a"], e) for e in ends) > NEAR for x in bore[0]):
            return None
    n = len(runs)
    ln = _length(runs)
    return {"pipe": runs, "bore": bore[0] if bore else [], "d": d, "d_in": d_in, "closed": closed, "length": ln, "holes": [],
            "volume": math.pi / 4 * (d * d - d_in * d_in) * ln, "approx": False, "complete": True, "obstacles": [],
            "explained_pct": None, "steps": 2 * n * (2 if d_in else 1), "plane": None, "frame": None}


def _run_steps(run: dict, d: float, move: Any, before: int) -> list[dict]:
    a = add(run["a"], move)
    if run["kind"] == "line":
        w = unit(sub(run["b"], run["a"]))
        side = unit(cross(w, (0, 0, 1) if abs(w[2]) < 0.9 else (1, 0, 0)))
        steps = [G._free_plane(a, w, side), {"tool": "sketch_circle", "plane": f"${before + 1}.plane_id", "cx": 0.0, "cy": 0.0,
                                             "diameter": round(d, 6)}]
        return steps + [{"tool": "extrude", "mode": "add", "profile_id": f"${before + 2}.profile_id",
                         "distance": round(math.dist(run["a"], run["b"]), 6)}]
    u = unit(sub(run["a"], run["center"]))               # a partial turn starts on the sketch plane, towards its normal
    big, t = run["radius"], run["angle"]

    def misses(way: Any) -> tuple[bool, float]:          # half a turn ends in the right place either way round: then the
        on = math.atan2(dot(run["mid"], way), dot(run["mid"], u)) % (2 * math.pi)              # middle decides
        return on > t, math.dist(add([big * math.cos(t) * v for v in u], way, big * math.sin(t)), sub(run["b"], run["center"]))
    way = cross(run["axis"], u)
    way = min((way, [-v for v in way]), key=misses)
    r = d / 2
    return [G._free_plane(add(run["center"], move), way, u),
            {"tool": "revolve", "plane": f"${before + 1}.plane_id", "mode": "add",
             "points": [[round(big - r, 6), 0.0, 1.0], [round(big + r, 6), 0.0, 1.0]], "axis": [[0.0, 0.0], [0.0, 100.0]],
             "angle_deg": round(math.degrees(run["angle"]), 9)}]


def _solid(runs: list[dict], d: float, name: str, move: Any, before: int) -> list[dict]:
    steps: list[dict] = []
    names = []
    for i, run in enumerate(runs):
        names.append(name if i == 0 else f"{name} RUN {i + 1}")
        steps.append({"tool": "add_body", "name": names[-1]})
        steps += _run_steps(run, d, move, before + len(steps))
    if len(names) > 1:
        steps.append({"tool": "union", "bodies": names})
    return steps


def steps_for(r: dict, name: str, move: Any) -> list[dict]:
    steps = _solid(r["pipe"], r["d"], name, move, 0)
    if r["d_in"]:
        steps += _solid(r["bore"], r["d_in"], f"{name} BORE", move, len(steps))
        steps.append({"tool": "subtract", "targets": [name], "tools": [f"{name} BORE"], "keep_tools": False})
    return steps
