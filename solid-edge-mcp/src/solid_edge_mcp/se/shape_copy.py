"""recreate_shape: another body rebuilt natively, proven by comparison, or copied exactly (gotchas G87-G90).

The order of work (tools/shape3d.py drives it):
1. plan(): read the source body. Everything understood -> build steps.
2. plan_without_rounds(): else copy the body into the target part as a helper (exact_copy), take its edge rounds off with
   Solid Edge's own Delete Rounds (or work the sharp body out, shape_sharp), read it, note which edge had which radius.
3. The steps run, the rounds go back on, compare() proves the result.
4. Not identical -> the exact copy stays and the attempt goes."""
from __future__ import annotations

import math
import time
from typing import Any

from . import design, faces as se_faces, part, shape_read, shape_sharp, surfacing
from . import shape_features as F
from . import shape_geom as G
from .shape_geom import parallel
from ..core.safety import quiet_alerts
from ..core.util import safe

HELPER = "SHAPE HELPER"
ROUNDS_TIME = 20.0  # s: taking rounds off one group at a time is given up after that
SCULPTED = 30       # a piece with more free-form faces isn't even tried (reading takes 10-20 s, nothing ever came of it)


# ---- which faces are rounds (pure geometry) --------------------------------------
def round_radius(f: dict) -> float:
    return f["r2"] if f["kind"] == "torus" else f["r"] if f["kind"] in ("cylinder", "sphere") else abs(f["round"])


def find_rounds(faces: list[dict], edges: dict[int, dict]) -> list[dict]:
    """Faces that look like edge rounds: a ball rolled along an edge leaves a narrow face that runs smoothly into both
    neighbours. A radius of the body's own size is a bowed side, no round."""
    by_id = {f["id"]: f for f in faces}
    big = 0.25 * math.dist(*G.piece_box(faces, edges))
    out = []
    for f in faces:
        if f["kind"] in ("plane", "cone") or (f["kind"] != "other" or f.get("round")) and round_radius(f) > big:
            continue
        if f["kind"] == "torus" or f["kind"] == "sphere":
            out.append(f)
        elif f["kind"] == "other" and f.get("round") and G.smooth_edges(f, by_id, edges):
            out.append(f)
        elif f["kind"] == "cylinder" and f["sweep"] < math.pi - 0.02 and G.smooth_edges(f, by_id, edges) >= 2:
            out.append(f)
    return out


def joined(rounds: list[dict], edges: dict[int, dict]) -> list[list[dict]]:
    """Rounds that touch each other belong together; the smallest group first."""
    left = {f["id"]: f for f in rounds}
    out = []
    while left:
        stack, group = [next(iter(left))], []
        while stack:
            k = stack.pop()
            if k in left:
                group.append(left.pop(k))
                stack += [h for e in group[-1]["edges"] for h in edges[e]["faces"] if h in left]
        out.append(group)
    return sorted(out, key=len)


def round_sets(faces: list[dict], edges: dict[int, dict], reading: dict | None) -> list[list[dict]]:
    """What to take off, most careful first: not the ones an outline explains anyway (cylinders along the reading's
    axis), then all. Nothing when so many free-form faces stay that the sharp body couldn't be read either."""
    every = find_rounds(faces, edges)
    ids = {f["id"] for f in every}
    if sum(f["kind"] == "other" and f["id"] not in ids for f in faces) > F.MOST_SKINS:
        return []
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
    ends: list[tuple] = []                                   # (radius, end point, direction away from it)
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
        ends += [(k, p, G.unit(G.sub(q, p))) for p, q in ((pts[0], pts[1]), (pts[-1], pts[-2]))]
    for r, v, _ in ends:
        low = [(s, d) for s, q, d in ends if s < r and math.dist(q, v) < 1e-3]
        if len(low) == 2 and low[0][0] == low[1][0]:
            groups[low[0][0]].append([round(x, 5) for x in _new_arc(v, low[0][1], low[1][1], r)])
    return [{"radius": r, "near": groups[r]} for r in sorted(groups, reverse=True)]


def _new_arc(v: Any, a: Any, b: Any, r: float) -> list[float]:
    """The middle of the arc a bigger round (radius r) leaves at its end, between the edges that ran from v along a and b before: the smaller
    round goes on over it. [LIVE 2026-12-26] Solid Edge follows such an arc by itself at one end and not at the other."""
    mid = G.unit(G.add(a, b)) if G.dot(a, b) > -1 + 1e-9 else a
    half = math.sqrt(max((1 - G.dot(a, b)) / 2, 1e-12))      # sine of half the corner's angle
    return G.add(v, mid, r / half - r)


# ---- plans -----------------------------------------------------------------------
def _plan(faces: list[dict], edges: dict[int, dict], volume: float | None, name: str) -> dict:
    groups = shape_read.pieces_of(faces, edges)
    free = max(sum(f["kind"] == "other" for f in g["faces"]) for g in groups)
    if free > SCULPTED:
        return {"ok": False, "steps": [], "why": [f"{free} free-form faces: too sculpted to rebuild"], "readings": [], "names": []}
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
        if r["obstacles"] or not r["bases"]:
            missing.append(f"{len(r['obstacles'])} of {len(g['faces']) + sum(map(len, g['hollows']))} faces fit no simple feature")
            continue
        if not r["complete"] and pct is not None and not 80 < pct < 125:
            missing.append(f"the features found give {pct:.0f} % of the body's volume")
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
    n = b.Faces(1).Count
    if n > shape_read.MAX_FACES:
        return {"ok": False, "steps": [], "why": [f"{n} faces: too many to read"], "names": [], "rounds": [], "round_sets": [],
                "faces": n}
    faces, edges = shape_read.extract(b)
    p = _plan(faces, edges, part.body_volume(b) * 1e9, name)
    p["rounds"] = []
    p["round_sets"] = []
    p["sign"] = (round(part.body_volume(b) * 1e9), *sorted((f["kind"], round(f["area"], 1)) for f in faces))
    if not p["ok"]:
        one = p["readings"][0] if len(p["readings"]) == 1 else None
        p["round_sets"] = [[f["pt"] for f in s] for s in round_sets(faces, edges, one)]
    p.pop("readings")
    p["faces"] = len(faces)
    return p


def exact_copy(src: Any, body: str, doc: Any, name: str) -> str:
    """The body of another open part as an exact copy (a plain body without history).
    Models.AddBodyByTag only works in an empty part: with a body there it adds nothing and returns the FIRST body, without
    any error (G89). So: a new body with a tiny block, whose geometry is then replaced."""
    _, b = shape_read.find_body(src, body)
    want = _measures(b)
    close_pending(doc)
    part.add_body(doc, name)
    close_pending(doc)
    m = part._model_named(doc, name)
    try:
        with quiet_alerts(doc.Application):
            m.ReplaceBodyByTag(b.Tag)
        got = _measures(part._model_named(doc, name).Body)
        why = f"{want['faces']} faces -> {got['faces']}"
        good = got["faces"] == want["faces"] and max(abs(p - q) for p, q in zip(got["box"], want["box"])) <= 1e-3 and \
            abs(got["volume"] - want["volume"]) <= 1e-6 * abs(want["volume"])
    except Exception as e:  # noqa: BLE001
        good, why = False, f"{e}"[:120]
    if not good:
        left = remove(doc, [name])
        raise RuntimeError(f"Solid Edge did not copy the body '{body}' ({why})" + (f"; left behind: {left}" if left else "."))
    return name


def _measures(b: Any) -> dict:
    """Number of faces, box (mm) and volume (m3) of a body, fresh from Solid Edge."""
    lo, hi = b.GetRange([0.0] * 3, [0.0] * 3)
    return {"faces": b.Faces(1).Count, "box": [v * 1000 for v in (*lo, *hi)], "volume": part.body_volume(b)}


def close_pending(doc: Any) -> None:
    """An added body that has no geometry yet (a build that stopped there): give it a tiny block, else Solid Edge refuses the
    next new body (0x807B003F). [LIVE 2026-12-26] A sweep or loft that failed has spent the new body already: the block then lands on
    the active body, and is undone."""
    if doc.FullName not in part._PENDING_BODY:
        return
    count = lambda: safe(lambda: int(doc.UndoTransactionCount()))                                                   # noqa: E731
    sk = part.sketch_rectangle(doc, "top", 0.0, 0.0, 1.0, 1.0)
    had = count()
    try:
        part.extrude(doc, sk["profile_id"], 1.0, "normal", "add")
    except Exception:  # noqa: BLE001 - what went wrong before is what counts
        part._PENDING_BODY.pop(doc.FullName, None)
        now = count()
        if had is not None and now is not None and now > had:
            safe(lambda: doc.Undo(now - had))


def helpers(doc: Any) -> list[str]:
    """The helper copies in the part."""
    return [n for n in (safe(lambda m=m: m.BodyName) for m in part._design_models(doc)) if n and n.startswith(HELPER)]


def bodies(doc: Any) -> set[str]:
    return {safe(lambda m=m: m.BodyName) or "" for m in part._design_models(doc)}


def remove(doc: Any, names: list[str]) -> list[str]:
    """Delete own bodies; returns the ones that stay (Solid Edge can't lose its only body)."""
    for n in names:
        if n in bodies(doc):
            safe(lambda n=n: design.delete_body(doc, n, False))
    have = bodies(doc)
    return [n for n in names if n in have]


def marks() -> tuple[set[str], set[str]]:
    """The surfaces and planes made so far."""
    return set(surfacing._SURFACES), set(part._PLANES)


def tidy(doc: Any, before: tuple[set[str], set[str]]) -> int:
    """Delete the surfaces and planes that steps have made since marks(): the finished body doesn't need them. Returns how
    many could not be deleted."""
    left = 0
    for table, old in ((surfacing._SURFACES, before[0]), (part._PLANES, before[1])):
        for k in [k for k in reversed(list(table)) if k not in old and table[k][0].lower() == doc.FullName.lower()]:
            try:
                table.pop(k)[1].Delete()
            except Exception:  # noqa: BLE001
                left += 1
    return left


def _take_off(doc: Any, name: str, rounds: list[dict]) -> int:
    """Solid Edge's own Delete Rounds on these faces; the number of faces the body has afterwards (as before = it can't)."""
    m = part._model_named(doc, name)
    fs = m.Body.Faces(1)
    n0 = fs.Count
    items = []
    for f in (fs.Item(i) for i in range(1, n0 + 1)):
        lo, hi = f.GetParamRange([0.0] * 2, [0.0] * 2)[:2]
        p = [v * 1000 for v in shape_read._triples(f.GetPointAtParam(1, [(a + b) / 2 for a, b in zip(lo, hi)], [0.0] * 3))[0]]
        if any(math.dist(p, r["pt"]) < 0.01 for r in rounds):    # face tags change with every edit, places don't
            items.append(f)
    if not items:
        return n0
    se_faces._activate(m)
    try:
        with quiet_alerts(doc.Application):
            m.DeleteBlends.Add(m.Body.CreateCollection(1, len(items), items))
    except Exception:  # noqa: BLE001 - E_NOINTERFACE although it worked (G67); judged by the result
        pass
    safe(lambda: se_faces._commit(doc, name))
    return part._model_named(doc, name).Body.Faces(1).Count


def plan_without_rounds(src: Any, body: str, doc: Any, name: str, spots: list) -> dict:
    """The body with the rounds at `spots` taken off (on a helper copy in the target part), read again."""
    helper = exact_copy(src, body, doc, free_name(doc, HELPER))
    m = part._model_named(doc, helper)
    faces, edges = shape_read.extract(m.Body)
    rounds = [f for f in find_rounds(faces, edges) if any(math.dist(f["pt"], q) < 0.01 for q in spots)]
    if not rounds:
        return {"ok": False, "why": ["the edge rounds were not found again"], "helper": helper}
    groups = joined(rounds, edges)
    n = _take_off(doc, helper, rounds)
    until = time.perf_counter() + ROUNDS_TIME
    if n >= len(faces) and len(groups) > 1:                  # one that Solid Edge can't take off stops all of them
        for g in groups:
            if time.perf_counter() < until:
                n = _take_off(doc, helper, g)
    p = None
    if n < len(faces):
        m = part._model_named(doc, helper)
        sharp, es = shape_read.extract(m.Body)
        p = _plan(sharp, es, part.body_volume(m.Body) * 1e9, name)
    every, off = find_rounds(faces, edges), {f["id"] for f in rounds}
    torn = any(0 < sum(f["id"] in off for f in g) < len(g) for g in joined(every, edges))    # a chain that stays on in part can't be put back
    if p is None or not p["ok"] or torn:                     # by arithmetic: also chains of rounds that Solid Edge refuses as a whole
        for some in (every,) if torn or len(every) == len(rounds) else (rounds, every):
            got = shape_sharp.sharpened(faces, edges, some)
            q = _plan(got[0], got[1], got[2], name) if got else None
            if q and q["ok"]:
                p, es, rounds = q, got[1], some
                break
    if p is None:
        return {"ok": False, "why": ["Solid Edge can't take the edge rounds off"], "helper": helper, "stuck": True}
    p.pop("readings")
    p.update(helper=helper, rounds=rounded_edges(es, edges, rounds), faces=len(faces))
    return p
