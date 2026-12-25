"""recreate_shape: another body rebuilt natively, proven by comparison, or copied exactly (gotchas G87-G90).

The order of work (tools/shape3d.py drives it):
1. plan(): read the source body. Everything understood -> build steps.
2. plan_without_rounds(): else copy the body into the target part as a helper (Models.AddBodyByTag, exact), take its edge
   rounds off with Solid Edge's own Delete Rounds, read the sharp body, note which edge had which radius.
3. The steps run, the rounds go back on, compare() proves the result.
4. Not identical -> the exact copy stays and the attempt goes."""
from __future__ import annotations

import math
from typing import Any

from . import design, faces as se_faces, part, shape_read
from . import shape_features as F
from . import shape_geom as G
from .shape_geom import add, cross, dot, parallel, sub, unit
from ..core.safety import quiet_alerts
from ..core.util import safe

HELPER = "SHAPE HELPER"


# ---- which faces are rounds (pure geometry) --------------------------------------
def round_radius(f: dict) -> float:
    return f["r2"] if f["kind"] == "torus" else f["r"] if f["kind"] in ("cylinder", "sphere") else abs(f["round"])


def _normal_near(f: dict, p: Any) -> list[float]:
    """A face's normal at a point of its edge."""
    if f["kind"] == "plane":
        return f["n"]
    if f["kind"] in ("cylinder", "sphere", "torus"):
        d = sub(p, f["base"])
        if f["kind"] != "sphere":
            flat = add(d, f["axis"], -dot(d, f["axis"]))
            d = flat if f["kind"] == "cylinder" else sub(d, [v * f["r"] for v in unit(flat)])
        d = unit(d)
        s, n = min(f["samples"], key=lambda q: math.dist(q[0], p))
        k = sub(s, f["base"])
        if f["kind"] != "sphere":
            fl = add(k, f["axis"], -dot(k, f["axis"]))
            k = fl if f["kind"] == "cylinder" else sub(k, [v * f["r"] for v in unit(fl)])
        return d if dot(k, n) > 0 else [-v for v in d]
    return min(f["samples"], key=lambda q: math.dist(q[0], p))[1]


def find_rounds(faces: list[dict], edges: dict[int, dict]) -> list[dict]:
    """Faces that look like edge rounds: a ball rolled along an edge leaves a narrow face that runs smoothly into both
    neighbours."""
    by_id = {f["id"]: f for f in faces}
    out = []
    for f in faces:
        if f["kind"] == "torus" or (f["kind"] == "other" and f.get("round")) or f["kind"] == "sphere":
            out.append(f)
        elif f["kind"] == "cylinder" and f["sweep"] < math.pi - 0.02:
            smooth = 0
            for e in (edges[k] for k in f["edges"]):
                mid = e["pts"][len(e["pts"]) // 2] if len(e["pts"]) > 2 else [(a + b) / 2 for a, b in zip(*e["pts"])]
                for h in e["faces"]:
                    if h != f["id"] and h in by_id:
                        lim = 0.9 if by_id[h]["kind"] == "other" else 0.9999
                        smooth += dot(_normal_near(by_id[h], mid), _normal_near(f, mid)) > lim
            if smooth >= 2:
                out.append(f)
    return out


def round_sets(faces: list[dict], edges: dict[int, dict], reading: dict | None) -> list[list[dict]]:
    """What to take off, most careful first: not the ones an outline explains anyway (cylinders along the reading's
    axis), then all."""
    every = find_rounds(faces, edges)
    b = reading["bases"][0] if reading and reading["bases"] else None
    w = b["frame"][2] if b and b.get("frame") else None
    some = [f for f in every if not (w and f["kind"] == "cylinder" and parallel(f["axis"], w))]
    return [s for i, s in enumerate((some, every)) if s and (i == 0 or len(every) != len(some))]


def _line_gap(p: Any, pts: list) -> float:
    return min((part._gap_to(p, a, b) for a, b in zip(pts, pts[1:])), default=math.inf)


def rounded_edges(sharp: dict[int, dict], before: dict[int, dict], rounds: list[dict]) -> list[dict]:
    """The sharp body's edges that were not there before, with the radius of the round that sat on each:
    [{"radius", "near": [points]}], biggest radius first."""
    groups: dict[float, list] = {}
    small = min(round_radius(f) for f in rounds)
    for e in sharp.values():
        pts = e["pts"]
        mid = pts[len(pts) // 2] if len(pts) > 2 else [(a + b) / 2 for a, b in zip(*pts)]
        if any(_line_gap(mid, o["pts"]) < 0.1 * small for o in before.values()):
            continue
        near = min(rounds, key=lambda f: min(math.dist(p, mid) for p, _ in f["samples"]))
        r = round(round_radius(near), 4)
        k = next((q for q in groups if abs(q - r) < 2e-3), r)
        groups.setdefault(k, []).append([round(v, 5) for v in mid])
    return [{"radius": r, "near": groups[r]} for r in sorted(groups, reverse=True)]


# ---- plans -----------------------------------------------------------------------
def _plan(faces: list[dict], edges: dict[int, dict], volume: float, name: str) -> dict:
    groups = shape_read.pieces_of(faces, edges)
    alone = sum(len(g["at"]) for g in groups) == 1
    steps: list[dict] = []
    names: list[str] = []
    missing: list[str] = []
    readings = []
    for g in groups:
        r = F.read(g["faces"], edges, volume if alone else None, g["hollows"])
        readings.append(r)
        # the comparison afterwards is the proof: a volume that is a little off (Solid Edge's own figure is, on free-form
        # bodies) doesn't stop an attempt, a face nothing explains does
        pct = r["explained_pct"]
        if r["obstacles"] or not r["bases"] or (not r["complete"] and pct is not None and not 80 < pct < 125):
            missing.append(f"{len(r['obstacles'])} of {len(g['faces'])} faces fit no simple feature")
            continue
        for at in g["at"]:
            nm = name if not names else f"{name} PIECE {len(names) + 1}"
            st, why = F.steps_for(r, nm, at)
            F.append(steps, st)
            names.append(nm)
            missing += why
    if len(names) > 1:
        steps.append({"tool": "union", "bodies": names})
    return {"ok": bool(steps) and not missing, "steps": steps, "why": list(dict.fromkeys(missing)), "readings": readings,
            "names": names}


def free_name(doc: Any, name: str) -> str:
    taken = {(safe(lambda m=m: m.BodyName) or "").lower() for m in part._design_models(doc)}
    out, n = name, 2
    while out.lower() in taken:
        out, n = f"{name} {n}", n + 1
    return out


def plan(src: Any, body: str, name: str) -> dict:
    """Read the source body (nothing is changed)."""
    nm, b = shape_read.find_body(src, body)
    faces, edges = shape_read.extract(b)
    p = _plan(faces, edges, part.body_volume(b) * 1e9, name)
    p["rounds"] = []
    p["round_sets"] = []
    if not p["ok"]:
        one = p["readings"][0] if len(p["readings"]) == 1 else None
        p["round_sets"] = [[f["pt"] for f in s] for s in round_sets(faces, edges, one)]
    p.pop("readings")
    p["faces"] = len(faces)
    return p


def exact_copy(src: Any, body: str, doc: Any, name: str) -> str:
    """The body of another open part as an exact copy (a plain body without history)."""
    _, b = shape_read.find_body(src, body)
    before = {safe(lambda m=m: m.BodyName) for m in part._design_models(doc)}
    m = doc.Models.AddBodyByTag(b.Tag)
    m = m if m is not None else next(x for x in part._design_models(doc) if x.BodyName not in before)
    m.BodyName = name
    return name


def close_pending(doc: Any) -> None:
    """A build that stopped right after add_body: give the empty body a small block, else Solid Edge refuses the next
    new body (0x807B003F)."""
    if doc.FullName in part._PENDING_BODY:
        sk = part.sketch_rectangle(doc, "top", 0.0, 0.0, 1.0, 1.0)
        part.extrude(doc, sk["profile_id"], 1.0, "normal", "add")


def remove(doc: Any, names: list[str]) -> list[str]:
    """Delete own bodies; returns the ones that stay (Solid Edge can't lose its only body)."""
    left = []
    have = {safe(lambda m=m: m.BodyName) for m in part._design_models(doc)}
    for n in names:
        if n in have:
            try:
                design.delete_body(doc, n, False)
            except Exception:  # noqa: BLE001
                left.append(n)
    return left


def plan_without_rounds(src: Any, body: str, doc: Any, name: str, spots: list) -> dict:
    """The body with the rounds at `spots` taken off (on a helper copy in the target part), read again."""
    helper = exact_copy(src, body, doc, free_name(doc, HELPER))
    m = part._model_named(doc, helper)
    faces, edges = shape_read.extract(m.Body)
    rounds = [f for f in find_rounds(faces, edges) if any(math.dist(f["pt"], q) < 0.01 for q in spots)]
    if not rounds:
        return {"ok": False, "why": ["the edge rounds were not found again"], "helper": helper}
    ids = {f["id"] for f in rounds}
    fs = m.Body.Faces(1)
    items = [f for f in (fs.Item(i) for i in range(1, fs.Count + 1)) if int(f.Tag) in ids]
    se_faces._activate(m)
    err = None
    try:
        with quiet_alerts(doc.Application):
            m.DeleteBlends.Add(m.Body.CreateCollection(1, len(items), items))
    except Exception as e:  # noqa: BLE001 - E_NOINTERFACE although it worked (G67); judged by the result
        err = e
    safe(lambda: se_faces._commit(doc, helper))
    m = part._model_named(doc, helper)
    sharp, es = shape_read.extract(m.Body)
    if len(sharp) >= len(faces):
        return {"ok": False, "why": [f"Solid Edge can't take the edge rounds off ({str(err)[:120]})"], "helper": helper}
    p = _plan(sharp, es, part.body_volume(m.Body) * 1e9, name)
    p.pop("readings")
    p.update(helper=helper, rounds=rounded_edges(es, edges, rounds), faces=len(faces))
    return p
