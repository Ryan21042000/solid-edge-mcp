"""A body with eased edges -> the same body with sharp ones, by arithmetic (no Solid Edge). A round between two flat faces becomes the line
where they meet, every corner blend becomes one point. For the chains of rounds that Solid Edge's own Delete Rounds refuses as a whole,
e.g. a wooden frame with all its edges eased (gotchas G105)."""
from __future__ import annotations

import numpy as np

from .shape_features import loop_area
from .shape_geom import dot, parallel, sub, unit

SAME = 1e-3            # mm: ends of edges that are the same point
FLAT = 0.02            # mm: how far a new corner may lie off the faces that meet there
REACH = 8.0            # a new corner lies at most this many radii away from the round it replaces


def _numbers(edges: dict[int, dict]) -> tuple[dict[int, tuple[int, int]], np.ndarray]:
    """({edge: (number of its first point, of its last)}, the points)."""
    pts: list = []
    ends = {}
    for k, e in edges.items():
        two = []
        for p in (e["pts"][0], e["pts"][-1]):
            near = np.flatnonzero(np.abs(np.array(pts) - p).max(1) < SAME) if pts else []
            if not len(near):
                pts.append(p)
            two.append(int(near[0]) if len(near) else len(pts) - 1)
        ends[k] = (two[0], two[1])
    return ends, np.array(pts, float)


def _sides(f: dict, edges: dict[int, dict], flat: dict[int, dict]) -> list[tuple[int, int]] | None:
    """[(edge, flat face)] x 2 when f runs along ONE sharp edge between two flat faces, else None (a corner)."""
    if f["kind"] != "cylinder":
        return None
    out = []
    for k in f["edges"]:
        e = edges[k]
        if e["kind"] == "line" and parallel(unit(sub(e["pts"][1], e["pts"][0])), f["axis"]):
            other = [h for h in e["faces"] if h != f["id"]]
            if len(other) != 1 or other[0] not in flat:
                return None
            out.append((k, other[0]))
    return out if len(out) == 2 and out[0][1] != out[1][1] else None


def sharpened(faces: list[dict], edges: dict[int, dict], rounds: list[dict]) -> tuple[list[dict], dict[int, dict], float | None] | None:
    """(faces, edges, volume) without the rounds, in the form shape_read.extract gives; volume only when every face is flat. None = the
    rounds touch curved faces, or the flat ones don't meet in clear corners."""
    gone = {f["id"] for f in rounds}
    flat = {f["id"]: f for f in faces if f["kind"] == "plane"}
    ends, pts = _numbers(edges)
    boss = list(range(len(pts)))

    def top(i: int) -> int:
        while boss[i] != i:
            boss[i] = boss[boss[i]]
            i = boss[i]
        return i
    line_of: dict[int, tuple[int, list[int]]] = {}           # long side of a round -> (the new edge's number, its two faces)
    size: dict[int, float] = {}
    for f in rounds:
        r = f["r2"] if f["kind"] == "torus" else f["r"] if f["kind"] in ("cylinder", "sphere") else abs(f["round"])
        two = _sides(f, edges, flat)
        for k, _ in two or ():
            line_of[k] = (min(e for e, _ in two), [h for _, h in two])
        for k in f["edges"]:
            for i in ends[k]:
                size[i] = max(size.get(i, 0.0), r)
            if k not in line_of:
                boss[top(ends[k][0])] = top(ends[k][1])
    group: dict[int, list[int]] = {}
    for i in size:
        group.setdefault(top(i), []).append(i)
    meet: dict[int, set[int]] = {g: set() for g in group}
    for k, e in edges.items():
        for g in {top(i) for i in ends[k]} & set(group):
            around = [h for h in e["faces"] if h not in gone]
            if any(h not in flat for h in around):
                return None                                  # a curved face ends here: its edges would change too
            meet[g].update(around)
    at: dict[int, np.ndarray] = {}
    for g, own in group.items():
        if len(meet[g]) < 2:
            return None
        n = np.array([flat[h]["n"] for h in meet[g]], float)
        d = np.array([dot(flat[h]["n"], flat[h]["pt"]) for h in meet[g]])
        mid = pts[own].mean(0)
        at[g] = mid + np.linalg.lstsq(n, d - n @ mid, rcond=1e-3)[0]        # the nearest point where all of them meet
        if np.abs(n @ at[g] - d).max() > FLAT or np.linalg.norm(pts[own] - at[g], axis=1).max() > REACH * max(size[i] for i in own):
            return None
    new: dict[int, dict] = {}

    def follow(k: int) -> int | None:
        """The new number of an edge of a face that stays; None = it has shrunk to a point."""
        e, (a, b) = edges[k], ends[k]
        a, b = top(a), top(b)
        if a not in at and b not in at:
            new.setdefault(k, dict(e, faces=list(e["faces"])))
            return k
        if a == b:
            return None
        no, two = line_of.get(k, (k, e["faces"]))
        new.setdefault(no, {"id": no, "kind": "line", "pts": [list(map(float, at.get(i, pts[i]))) for i in (a, b)], "closed": False,
                            "faces": list(two)})
        return no
    out = []
    for f in faces:
        if f["id"] in gone:
            continue
        if f["id"] not in flat:
            for k in f["edges"]:
                follow(k)
            out.append(f)
            continue
        rings = [{"outer": lp["outer"], "edges": [n for n in map(follow, lp["edges"]) if n is not None]}
                 for lp in f.get("loops") or [{"outer": True, "edges": f["edges"]}]]
        if any(e["kind"] != "line" and (top(ends[k][0]) in at or top(ends[k][1]) in at) and top(ends[k][0]) != top(ends[k][1])
               for k, e in ((k, edges[k]) for k in f["edges"])) or any(len(r["edges"]) < 1 for r in rings):
            return None
        area = sum((1 if r["outer"] else -1) * loop_area(r["edges"], new) for r in rings)
        if area <= 0:
            return None
        out.append(dict(f, area=area, edges=[n for r in rings for n in r["edges"]], **({"loops": rings} if "loops" in f else {})))
    if any(len(e["faces"]) != 2 or not all(n in g["edges"] for g in out if g["id"] in e["faces"]) for n, e in new.items()):
        return None
    if len(out) > len(flat):
        return out, new, None
    c = out[0]["pt"]
    volume = sum(f["area"] * dot(sub(f["pt"], c), f["n"]) for f in out) / 3
    return (out, new, volume) if volume > 0 else None
