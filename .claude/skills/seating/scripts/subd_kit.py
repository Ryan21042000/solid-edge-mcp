"""Subdivision (cage) modeling kit for Solid Edge - helpers + the TUB SHELL recipe (verified 2026-11-28,
dev/explore/subd_spike11.py + subd_spike12.py). Raw COM on the server's ComWorker (there are no
subdivision MCP tools yet); OFFLINE only (new scratch part); every build is logged to logs/actions.log.
Run with the SERVER venv:
  "c:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe" subd_kit.py tub [--name "Tub Chair"]
      [--w 720 --d 700 --seat 420 --rim 750 --arm 150 --back 150 --floor 40 --tilt 60 --arm-drop 80 --round 90]
Prints JSON (document, per-step cage faces / volume).

Rules learned the hard way (G31):
- MoveConnectedFaceType: 0 ExtendTrim, 1 TIP = plain move, 2 LIFT = extrude (+side faces). Use TIP to shape.
- Cut LOOPS, not single faces: a split on one face leaves n-gons on its neighbours. loop_cut() splits every face a
  plane crosses as one chain with SplitFacesNonUniform (exact positions = xyz points on the first face's edges).
- SplitFacesWithOffset on a smooth cube face pokes it into 4 TRIANGLES around a pole (not an inset): avoid.
- Faces / edges must come from the FEATURE (feature.Faces(1) planar = cage, feature.Edges(1)); re-fetch after
  every operation (the cage is rebuilt)."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import log_action, quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
PLANAR = -1909484335          # geometry type of planar faces (cage faces)
TIP, LIFT = 1, 2
EPS = 1e-6
TEMPLATE = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


# ---------- geometry helpers (meters inside, mm in reports) ----------
def rng(o: Any) -> tuple[list[float], list[float]]:
    r = o.GetRange([0.0] * 3, [0.0] * 3)
    return list(r[0]), list(r[1])


def center(o: Any) -> list[float]:
    lo, hi = rng(o)
    return [(a + b) / 2 for a, b in zip(lo, hi)]


def mm(v) -> list[float]:
    return [round(x * 1000, 1) for x in v]


def cage_faces(feat: Any) -> list:
    ff = feat.Faces(1)
    return [f for f in (ff.Item(i) for i in range(1, ff.Count + 1)) if f.Geometry.Type == PLANAR]


def stats(feat: Any, k: int = 0) -> dict:
    _, c, s = feat.GetSubdivisionBodies()
    lo, hi = rng(c[k])
    return {"cage_faces": c[k].Faces(1).Count, "volume_mm3": round(s[k].Volume * 1e9, 1),
            "cage_range_mm": mm(lo + hi)}


# ---------- operations ----------
def loop_cut(app: Any, feat: Any, axis: int, cuts: list[float]) -> dict:
    """Edge loops on the planes <axis> = c for c in cuts: every cage face crossed by ALL the planes is split, as
    ONE chain (each face with the edge the loop enters by and the edge it leaves by)."""
    def crossed(face):
        fe = face.Edges
        return [e for e in (fe.Item(i) for i in range(1, fe.Count + 1))
                if rng(e)[0][axis] < cuts[0] - EPS and rng(e)[1][axis] > cuts[0] + EPS]

    faces = [f for f in cage_faces(feat)
             if all(rng(f)[0][axis] < c - EPS and rng(f)[1][axis] > c + EPS for c in cuts)]
    if not faces:
        return {"crossed_faces": 0}
    data = [(f, crossed(f)) for f in faces]
    if any(len(es) != 2 for _, es in data):
        raise RuntimeError("loop_cut: a crossed face is not a quad crossed by exactly 2 edges")
    chain, used = [(data[0][0], data[0][1][0], data[0][1][1])], {0}
    while True:
        end_c, nxt = center(chain[-1][2]), None
        for j, (f, es) in enumerate(data):
            if j in used:
                continue
            for k in (0, 1):
                if sum((a - b) ** 2 for a, b in zip(center(es[k]), end_c)) < 1e-7:
                    nxt = (j, f, es[k], es[1 - k])
                    break
            if nxt:
                break
        if nxt is None:
            break
        used.add(nxt[0])
        chain.append(nxt[1:])

    def pts(edge):
        out = []
        for c in cuts:
            p = center(edge)
            p[axis] = c
            out.extend(p)
        return out

    fs, ss, es_ = [c[0] for c in chain], [c[1] for c in chain], [c[2] for c in chain]
    with quiet_alerts(app):
        feat.SplitFacesNonUniform(len(chain), fs, ss, es_, len(cuts), pts(ss[0]), pts(es_[0]))
    return {"chain": len(chain), **stats(feat)}


def move(app: Any, feat: Any, items: list, direction, dist: float, kind: int = TIP) -> None:
    """Move cage FACES (TIP = plain, LIFT = extrude) or EDGES (TIP) along direction by dist (m)."""
    with quiet_alerts(app):
        feat.Parent.SyncLinearMove(len(items), items, kind, 0, None, 0.0, 0.0, 0.0, direction[0], direction[1],
                                   direction[2], None, dist, False, False)


def edges_where(feat: Any, pred) -> list:
    """Feature edges whose range (lo, hi) satisfies pred(lo, hi). Cage edges are straight segments."""
    fe = feat.Edges(1)
    return [e for e in (fe.Item(i) for i in range(1, fe.Count + 1)) if pred(*rng(e))]


def top_cells(feat: Any, x_bounds: tuple[float, float], y_bounds: tuple[float, float]) -> dict:
    """Horizontal cage faces at the highest z, keyed (col, row) in {-1, 0, 1}: col by x vs x_bounds, row by y."""
    zt = max(center(f)[2] for f in cage_faces(feat))
    cells = {}
    for f in cage_faces(feat):
        lo, hi = rng(f)
        if hi[2] - lo[2] < EPS and abs(lo[2] - zt) < EPS:
            cx, cy = center(f)[:2]
            col = -1 if cx < x_bounds[0] else (1 if cx > x_bounds[1] else 0)
            row = -1 if cy < y_bounds[0] else (1 if cy > y_bounds[1] else 0)
            cells[(col, row)] = f
    return cells


# ---------- frame-based helpers (tilted cages: back cushions) ----------
def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def ends(e: Any) -> tuple[list[float], list[float]]:
    """True end points of a (straight) cage edge (m)."""
    s, t = e.GetEndPoints([0.0] * 3, [0.0] * 3)[:2]
    return list(s), list(t)


class Frame:
    """Box frame: origin o = the box's MIN corner, unit axes u (width), v (depth / up the cushion), w (thickness,
    the CROWN side is +w). Must be right-handed (u x v = w), or the cage may come out inverted."""

    def __init__(self, o, u, v, w):
        self.o, self.ax = list(o), [list(u), list(v), list(w)]

    def c(self, p, k: int) -> float:
        return _dot(_sub(p, self.o), self.ax[k])

    def world(self, a: float, b: float, c: float) -> list[float]:
        return [self.o[i] + a * self.ax[0][i] + b * self.ax[1][i] + c * self.ax[2][i] for i in range(3)]


def loop_cut_frame(app: Any, feat: Any, fr: Frame, k: int, cuts: list[float]) -> dict:
    """Edge loops on the planes fr-coordinate k = c (c in cuts): like loop_cut, for any (tilted) frame. Points on
    the start / end edges are interpolated between the edge's true end points."""
    def crd(e):
        a, b = ends(e)
        return fr.c(a, k), fr.c(b, k), a, b

    def crossed(face):
        fe = face.Edges
        out = []
        for e in (fe.Item(i) for i in range(1, fe.Count + 1)):
            ca, cb, _, _ = crd(e)
            if min(ca, cb) < cuts[0] - EPS and max(ca, cb) > cuts[0] + EPS:
                out.append(e)
        return out

    def spans(face):
        fe = face.Edges
        cs = [x for e in (fe.Item(i) for i in range(1, fe.Count + 1)) for x in crd(e)[:2]]
        return all(min(cs) < c - EPS and max(cs) > c + EPS for c in cuts)

    data = [(f, crossed(f)) for f in cage_faces(feat) if spans(f)]
    if not data:
        return {"crossed_faces": 0}
    if any(len(es) != 2 for _, es in data):
        raise RuntimeError("loop_cut_frame: a crossed face is not a quad crossed by exactly 2 edges")
    mid = lambda e: [(x + y) / 2 for x, y in zip(*ends(e))]  # noqa: E731
    chain, used = [(data[0][0], data[0][1][0], data[0][1][1])], {0}
    while True:
        end_c, nxt = mid(chain[-1][2]), None
        for j, (f, es) in enumerate(data):
            if j in used:
                continue
            for q in (0, 1):
                if sum((a - b) ** 2 for a, b in zip(mid(es[q]), end_c)) < 1e-7:
                    nxt = (j, f, es[q], es[1 - q])
                    break
            if nxt:
                break
        if nxt is None:
            break
        used.add(nxt[0])
        chain.append(nxt[1:])

    def pts(edge):
        ca, cb, a, b = crd(edge)
        out = []
        for c in cuts:
            t = (c - ca) / (cb - ca)
            out.extend(a[i] + t * (b[i] - a[i]) for i in range(3))
        return out

    fs, ss, es_ = [c[0] for c in chain], [c[1] for c in chain], [c[2] for c in chain]
    with quiet_alerts(app):
        feat.SplitFacesNonUniform(len(chain), fs, ss, es_, len(cuts), pts(ss[0]), pts(es_[0]))
    return {"chain": len(chain), "faces_total": len(cage_faces(feat))}


def cage_edges(feat: Any) -> list:
    """Straight cage edges of the feature (feature.Edges(1) = cage + body edges; body edges are curved)."""
    fe = feat.Edges(1)
    out = []
    for e in (fe.Item(i) for i in range(1, fe.Count + 1)):
        try:
            a, b = ends(e)
        except Exception:  # noqa: BLE001
            continue
        lo, hi = rng(e)
        # a straight edge's range box diagonal equals its chord length
        if abs(math.dist(lo, hi) - math.dist(a, b)) < 1e-6:
            out.append(e)
    return out


def face_points(face: Any) -> list[list[float]]:
    fe = face.Edges
    return [p for e in (fe.Item(i) for i in range(1, fe.Count + 1)) for p in ends(e)]


def build_cushion(app: Any, doc: Any, name: str, fr: Frame, size: tuple[float, float, float],
                  loops: tuple[float, float, float, float], crown: float, crown_extra_v0: float = 0.0,
                  taper: float = 0.0, taper_side: str = "max", bulge_u: float = 0.0, bulge_v0: float = 0.0,
                  bulge_v1: float = 0.0, extra_v_loops=(), w_rows: dict | None = None) -> dict:
    """SOFT BOX CUSHION from one smooth cube cage (all m):
    size = (U, V, W) along the frame axes (box from fr.o). loops = (s_u, s_v, s_w_base, s_w_crown): support-loop
    distances from the edges (smaller = tighter edge). bulge_*: the CENTRE cell of the side faces (u = 0 and U;
    v = 0; v = V) pushed out -> soft boxing instead of a flat side (user standard: no flat visible surfaces).
    The crown side (+w) keeps its centre at W while its perimeter ring of edges drops by `crown`
    (+ crown_extra_v0 more on the v = 0 edge, e.g. a back cushion's bottom tuck) -> a domed face that rounds into
    the sides at about W - crown. taper: the side at u = U (taper_side "max") or u = 0 ("min") moves inward by
    taper * (1 - v / V) (follows an arm's flare).
    Then Toggle to a DESIGN body named `name`: the subdivision body itself becomes the design body; the cage
    stays as a hidden construction body (verified 2026-11-28: cage Body.Visible already False)."""
    U, V, W = size
    # loops = (s_u, s_v, s_w_base, s_w_crown) or (s_u, s_v0, s_v1, s_w_base, s_w_crown): s_v0 = front (v = 0) edge,
    # s_v1 = rear (v = V) edge - a bigger s_v0 = a rounder front (waterfall seat)
    if len(loops) == 5:
        su, sv0, sv1, sb, st = loops
    else:
        su, sv0, sb, st = loops
        sv1 = sv0
    log: dict = {"name": name}
    # Design Intent (live rules) OFF before any cage move (user rule 2026-11-28; a row move failed with it on)
    try:
        doc.SuspendLiveRules(True)
    except Exception:  # noqa: BLE001
        log["live_rules"] = "could not suspend"
    center = fr.world(U / 2, V / 2, W / 2)
    with quiet_alerts(app):
        feat = doc.Constructions.SubdivisionFeatures.AddSphere(center, fr.ax[0], fr.ax[1], fr.ax[2], U, V, W, 1)
    log["loops_u"] = loop_cut_frame(app, feat, fr, 0, [su, U - su])
    vcuts = sorted([sv0, V - sv1, *extra_v_loops])
    if len(vcuts) <= 2:
        log["loops_v"] = loop_cut_frame(app, feat, fr, 1, vcuts)
    else:   # [LIVE] 2026-11-28: 6 cuts in ONE SplitFacesNonUniform call raised E_FAIL; one at a time works
        log["loops_v"] = [loop_cut_frame(app, feat, fr, 1, [c]) for c in vcuts]
    wl = W - crown - st
    log["loops_w"] = loop_cut_frame(app, feat, fr, 2, [sb, wl])
    tol = 1e-5
    inner = {0: (su, U - su), 1: (sv0, V - sv1), 2: (sb, wl)}
    bulged = {}
    for k, side, amount, sign in ((0, 0.0, bulge_u, -1), (0, U, bulge_u, 1), (1, 0.0, bulge_v0, -1),
                                  (1, V, bulge_v1, 1)):
        if not amount:
            continue
        others = [j for j in (0, 1, 2) if j != k]
        cells = [f for f in cage_faces(feat)
                 if all(abs(fr.c(p, k) - side) < tol and all(inner[j][0] - tol <= fr.c(p, j) <= inner[j][1] + tol
                                                             for j in others) for p in face_points(f))]
        move(app, feat, cells, [sign * x for x in fr.ax[k]], amount)
        bulged[f"{'uv'[k]}={round(side * 1000, 1)}"] = len(cells)
    if bulged:
        log["bulged_cells"] = bulged
    down = [-x for x in fr.ax[2]]
    if crown:   # perimeter ring of the crown face: both ends at w = W and on the u / v boundary
        def ring(lo_v_only=False):
            out = []
            for e in cage_edges(feat):
                a, b = ends(e)
                if not all(abs(fr.c(p, 2) - W) < 1e-5 for p in (a, b)):
                    continue
                on = [any(abs(fr.c(p, k) - x) < 1e-5 for k, x in ((0, 0.0), (0, U), (1, 0.0), (1, V)))
                      for p in (a, b)]
                if lo_v_only:
                    on = [abs(fr.c(p, 1)) < 1e-5 for p in (a, b)]
                if all(on) and (lo_v_only or len({round(fr.c(p, 0), 5) for p in (a, b)}) == 1
                                or len({round(fr.c(p, 1), 5) for p in (a, b)}) == 1):
                    out.append(e)
            return out
        r = ring()
        move(app, feat, r, down, crown)
        log["crown_ring_edges"] = len(r)
        if crown_extra_v0:
            r0 = [e for e in cage_edges(feat) if all(abs(fr.c(p, 2) - (W - crown)) < 1e-5
                                                      and abs(fr.c(p, 1)) < 1e-5 for p in ends(e))]
            move(app, feat, r0, down, crown_extra_v0)
            log["crown_extra_v0_edges"] = len(r0)
    if taper:
        side_u = U if taper_side == "max" else 0.0
        inward = [(-1 if taper_side == "max" else 1) * x for x in fr.ax[0]]
        groups: dict[float, list] = {}
        for e in cage_edges(feat):
            a, b = ends(e)
            if all(abs(fr.c(p, 0) - side_u) <= su + 1e-5 for p in (a, b)) and \
                    abs(fr.c(a, 1) - fr.c(b, 1)) < 1e-5:
                groups.setdefault(round(fr.c(a, 1), 5), []).append(e)
        moved = {}
        for vk in sorted(groups):
            d = taper * (1 - vk / V)
            if d > 1e-6:
                # re-fetch: each move rebuilds the cage
                es = [e for e in cage_edges(feat) if all(abs(fr.c(p, 0) - side_u) <= su + 1e-5 for p in ends(e))
                      and all(abs(fr.c(p, 1) - vk) < 1e-5 for p in ends(e))]
                move(app, feat, es, inward, d)
                moved[round(vk * 1000, 1)] = [len(es), round(d * 1000, 1)]
        log["taper_rows_mm"] = moved
    if w_rows:
        # PROFILE ROWS ("align the cage to the drawing", 2026-11-28): every crown-face edge on the v = v_row
        # loop (incl. its slanted end segments to the dropped side edges) moves along w by dw -> the crown face
        # follows a side-view profile (e.g. a back cushion thinner at the bottom). v_row must be a v loop.
        rows = {}
        for v_row, dw in sorted(w_rows.items()):
            # top-face edges only: 1 mm above the crown support loop (1e-5 caught the side faces' vertical edges
            # ending ON that loop -> 5 edges, the move failed with E_FAIL, 2026-11-28)
            es = [e for e in cage_edges(feat) if all(abs(fr.c(p, 1) - v_row) < 1e-5 for p in ends(e))
                  and all(fr.c(p, 2) > wl + 1e-3 for p in ends(e))]
            if es and abs(dw) > 1e-7:
                move(app, feat, es, [(1 if dw > 0 else -1) * x for x in fr.ax[2]], abs(dw))
            rows[round(v_row * 1000, 1)] = [len(es), round(dw * 1000, 1)]
        log["w_rows_mm"] = rows
    log["subd"] = stats(feat)
    # to a named DESIGN body
    _, _cages, subds = feat.GetSubdivisionBodies()

    def body_name(i):
        try:
            return doc.Models.Item(i).BodyName
        except Exception:  # noqa: BLE001
            return None
    before = {body_name(i) for i in range(1, doc.Models.Count + 1)}
    with quiet_alerts(app):
        doc.Models.ToggleToDesigns.Add(1, [subds[0]])
    new = [doc.Models.Item(i) for i in range(1, doc.Models.Count + 1) if body_name(i) not in before]
    if len(new) != 1:
        raise RuntimeError(f"expected one new design body after ToggleToDesigns, got {len(new)}")
    new[0].BodyName = name
    lo, hi = new[0].Body.GetExactRange([0.0] * 3, [0.0] * 3)[:2]
    log["design_body"] = {"name": name, "volume_mm3": round(new[0].Body.Volume * 1e9, 1),
                          "range_mm": mm(list(lo) + list(hi))}
    return log


# ---------- recipe: tub chair shell ----------
def build_tub(app: Any, name: str, w: float, d: float, seat: float, rim: float, arm: float, back: float,
              floor: float, tilt: float, arm_drop: float, corner_round: float) -> dict:
    """All lengths in m. Cube cage w x d x seat -> loops (arm / back bands, floor support loop) -> LIFT the U
    (back row + both arm columns) to rim -> TIP: back rim rearward (tilt), arm fronts down (arm_drop), back
    corner edges diagonally inward (corner_round, rounds the plan)."""
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", TEMPLATE)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    doc.SuspendLiveRules(True)    # Design Intent OFF (user rule)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", name, ".par")))
    log: dict = {"document": doc.FullName}
    with quiet_alerts(app):
        feat = doc.Constructions.SubdivisionFeatures.AddSphere([0.0, 0.0, seat / 2], X, Y, Z, w, d, seat, 1)
    log["cube"] = stats(feat)
    xb, yb = (-w / 2 + arm, w / 2 - arm), (-d / 2 + back, d / 2 - back)
    log["loops_x"] = loop_cut(app, feat, 0, list(xb))
    log["loops_y"] = loop_cut(app, feat, 1, list(yb))
    if floor > 0:
        log["floor_loop"] = loop_cut(app, feat, 2, [floor])
    cells = top_cells(feat, xb, yb)
    u = [cells[k] for k in cells if k[1] == 1 or k[0] != 0]
    move(app, feat, u, Z, rim - seat, LIFT)
    log["lift_U"] = {"faces": len(u), **stats(feat)}
    if tilt:
        cells = top_cells(feat, xb, yb)
        move(app, feat, [cells[k] for k in cells if k[1] == 1], Y, tilt)
        log["back_tilt"] = stats(feat)
    if arm_drop:
        cells = top_cells(feat, xb, yb)
        move(app, feat, [cells[k] for k in cells if k[1] == -1 and k[0] != 0], [0.0, 0.0, -1.0], arm_drop)
        log["arm_fronts_down"] = stats(feat)
    if corner_round:
        for sx in (-1, 1):
            es = edges_where(feat, lambda lo, hi, sx=sx: abs(lo[0] - sx * w / 2) < EPS and abs(hi[0] - sx * w / 2)
                             < EPS and lo[1] > d / 2 - EPS)
            move(app, feat, es, [-sx / math.sqrt(2), -1 / math.sqrt(2), 0.0], corner_round)
        log["back_corners_round"] = stats(feat)
    with quiet_alerts(app):
        doc.Save()
    log_action("subd_kit.build_tub", {"w": w, "d": d, "seat": seat, "rim": rim, "arm": arm, "back": back,
                                      "floor": floor, "tilt": tilt, "arm_drop": arm_drop, "round": corner_round},
               doc.FullName, "ok", log.get("back_corners_round") or log.get("lift_U"))
    return log


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("recipe", choices=["tub"])
    ap.add_argument("--name", default="subd_tub")
    for k, v in (("w", 720), ("d", 700), ("seat", 420), ("rim", 750), ("arm", 150), ("back", 150), ("floor", 40),
                 ("tilt", 60), ("arm-drop", 80), ("round", 90)):
        ap.add_argument(f"--{k}", type=float, default=v, help="mm")
    a = ap.parse_args()
    m = {k: getattr(a, k.replace("-", "_")) / 1000 for k in
         ("w", "d", "seat", "rim", "arm", "back", "floor", "tilt", "arm-drop", "round")}
    w = ComWorker()
    w.start()
    try:
        job = lambda app: build_tub(app, a.name, m["w"], m["d"], m["seat"], m["rim"], m["arm"], m["back"],  # noqa: E731
                                    m["floor"], m["tilt"], m["arm-drop"], m["round"])
        print(json.dumps(w.submit(job, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()


if __name__ == "__main__":
    main()
