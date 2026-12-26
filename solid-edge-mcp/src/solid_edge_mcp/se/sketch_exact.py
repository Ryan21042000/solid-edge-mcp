"""Closed profile of TRUE straight lines + tangent arcs from sharp corners + a radius each (sketch_profile
exact=true; panel report 2026-12-17: a rounded corner cut needed 2 lines + 1 true arc, the spline / polygon
options were not exact). Geometry is pure (unit tested); the COM part draws Lines2d / Arcs2d joined by keypoint
relations like sketch_rectangle's rounded corners (G77)."""
from __future__ import annotations

import math
from typing import Any

from ..core.util import safe

Seg = tuple  # ("line", p, q) | ("arc", center, start, end)  - arcs counter-clockwise from start to end


def _signed_area(pts: list[tuple[float, float]]) -> float:
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def fillet_closed(corners: list[tuple[float, float, float]]) -> tuple[list[Seg], float]:
    """Closed outline through `corners` [(a, b, r)] -> CCW segments + the enclosed area (mm2). r = 0: sharp.
    The outline is turned counter-clockwise first (cut sides rely on it). A radius on a corner that turns the
    other way (concave) is a true inside arc too. Raises ValueError when a radius doesn't fit its edges."""
    pts = [(float(a), float(b)) for a, b, _ in corners]
    rad = [max(0.0, float(r)) for _, _, r in corners]
    if len(pts) < 3:
        raise ValueError("A closed profile needs at least 3 corners.")
    if _signed_area(pts) < 0:
        pts, rad = pts[::-1], rad[::-1]
    n = len(pts)
    for i in range(n):
        if math.dist(pts[i], pts[(i + 1) % n]) < 1e-6:
            raise ValueError(f"Two consecutive corners are the same: {pts[i]}")
    trim = [0.0] * n            # distance from corner i to its tangent points
    info = []                   # per corner: (u, v, cross, turn)
    for i in range(n):
        p0, p, p1 = pts[i - 1], pts[i], pts[(i + 1) % n]
        u = ((p[0] - p0[0]) / math.dist(p0, p), (p[1] - p0[1]) / math.dist(p0, p))
        v = ((p1[0] - p[0]) / math.dist(p, p1), (p1[1] - p[1]) / math.dist(p, p1))
        cross = u[0] * v[1] - u[1] * v[0]
        turn = math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1])))
        info.append((u, v, cross, turn))
        if rad[i] > 0 and abs(cross) > 1e-9:
            trim[i] = rad[i] * math.tan(turn / 2)
    for i in range(n):
        j = (i + 1) % n
        edge = math.dist(pts[i], pts[j])
        if trim[i] + trim[j] > edge + 1e-6:
            raise ValueError(f"The radii at {list(pts[i])} and {list(pts[j])} don't fit the {edge:.3f} edge "
                             "between them: make them smaller.")
    segs: list[Seg] = []
    area = _signed_area(pts)
    starts, ends = [], []
    for i in range(n):
        u, v, cross, turn = info[i]
        p = pts[i]
        t1 = (p[0] - u[0] * trim[i], p[1] - u[1] * trim[i])
        t2 = (p[0] + v[0] * trim[i], p[1] + v[1] * trim[i])
        starts.append(t2)
        ends.append(t1)
    for i in range(n):
        u, v, cross, turn = info[i]
        if trim[i] > 0:
            r = rad[i]
            nrm = (-u[1], u[0]) if cross > 0 else (u[1], -u[0])
            c = (ends[i][0] + nrm[0] * r, ends[i][1] + nrm[1] * r)
            if cross > 0:      # convex (left turn on a CCW outline): CCW arc t1 -> t2
                segs.append(("arc", c, ends[i], starts[i]))
                area -= r * r * (math.tan(turn / 2) - turn / 2)
            else:              # concave: the arc runs clockwise t1 -> t2 = CCW t2 -> t1
                segs.append(("arc_rev", c, starts[i], ends[i]))
                area += r * r * (math.tan(turn / 2) - turn / 2)
        j = (i + 1) % n
        if math.dist(starts[i], ends[j]) > 1e-9:
            segs.append(("line", starts[i], ends[j]))
    return segs, area


def draw(doc: Any, plane: str, corners_mm: list[tuple[float, float, float]], offset_mm: float = 0.0) -> dict:
    """Draw the fillet_closed outline on `plane` and register it (profile_id for extrude / revolve / loft)."""
    from . import part as P
    segs, area = fillet_closed(corners_mm)
    rp, plane_desc = P.resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    k = 1 / 1000
    objs = []   # (object, start key, end key) along the outline
    try:
        for s in segs:
            if s[0] == "line":
                obj = prof.Lines2d.AddBy2Points(s[1][0] * k, s[1][1] * k, s[2][0] * k, s[2][1] * k)
                objs.append((obj, P.igLineStart, P.igLineEnd))
            else:
                _, c, a, b = s
                obj = prof.Arcs2d.AddByCenterStartEnd(c[0] * k, c[1] * k, a[0] * k, a[1] * k, b[0] * k, b[1] * k)
                objs.append((obj, P.igArcStart, P.igArcEnd) if s[0] == "arc" else (obj, P.igArcEnd, P.igArcStart))
        rel = prof.Relations2d
        for i, (obj, _, end) in enumerate(objs):
            nobj, nstart, _ = objs[(i + 1) % len(objs)]
            rel.AddKeypoint(obj, end, nobj, nstart)
    except Exception:
        safe(lambda: prof.Delete())
        raise
    info = P._register(doc, prof, plane_desc, len(objs))
    P._PROFILE_AREA[info["profile_id"]] = abs(area)
    info.update(lines=sum(1 for s in segs if s[0] == "line"), arcs=sum(1 for s in segs if s[0] != "line"),
                expected_area_mm2=round(area, 3), exact=True)
    return info


def bulge_segments(points: list[list[float]]) -> tuple[list[Seg], float, list[list[float]]]:
    """Closed outline from [a, b] / [a, b, bulge] vertices (bulge = tan(arc angle / 4) of the segment that STARTS
    there, + = counter-clockwise, 0 = straight) -> CCW segments, area (mm2), the CCW vertices."""
    from .shape_geom import _arc, outline_moments
    pts = [[float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0] for p in points]
    if len(pts) < 2 or (len(pts) == 2 and not all(abs(p[2]) > 1e-9 for p in pts)):
        raise ValueError("A closed outline needs at least 3 points (or 2 arcs).")
    for p, q in zip(pts, pts[1:] + pts[:1]):
        if math.dist(p[:2], q[:2]) < 1e-4:
            raise ValueError(f"Two consecutive points are the same: {p[:2]}")
    area = outline_moments(pts)[0]
    if area < 0:
        n = len(pts)
        pts = [[*pts[-i % n][:2], -pts[(-i - 1) % n][2]] for i in range(n)]
        area = -area
    segs: list[Seg] = []
    for p, q in zip(pts, pts[1:] + pts[:1]):
        if abs(p[2]) < 1e-9:
            segs.append(("line", tuple(p[:2]), tuple(q[:2])))
        else:
            c = _arc(p, q, p[2])[0]
            segs.append(("arc", c, tuple(p[:2]), tuple(q[:2])) if p[2] > 0 else ("arc_rev", c, tuple(q[:2]), tuple(p[:2])))
    return segs, area, pts


def spline_segments(points: list[list[float]], splines: list[dict]) -> tuple[list[Seg], float]:
    """bulge_segments with exact B-splines: each spline {at, degree, poles, knots, weights} is the segment that starts at
    points[at] -> CCW segments (("spline", curve) for those) and the area (mm2)."""
    from . import shape_curve
    from .shape_geom import outline_moments
    pts = [[float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0] for p in points]
    n = len(pts)
    curves: dict[int, dict] = {}
    for s in splines:
        i, deg = int(s["at"]), int(s["degree"])
        c = {"degree": deg, "poles": [[float(v) for v in p[:2]] for p in s["poles"]],
             "knots": [float(v) for v in s["knots"]],
             "weights": [float(v) for v in s["weights"]] if s.get("weights") else None}
        k = len(c["poles"])
        if not 0 <= i < n or i in curves:
            raise ValueError(f"splines: at={i} must be the index of one of the {n} points, once.")
        if k < deg + 1 or len(c["knots"]) != k + deg + 1 or (c["weights"] and len(c["weights"]) != k):
            raise ValueError(f"splines at={i}: degree {deg} with {k} poles needs {k + deg + 1} knots (all of them, the "
                             "repeated end knots included) and one weight per pole, or no weights.")
        ends = (pts[i][:2], pts[(i + 1) % n][:2])
        if math.dist(c["poles"][0], ends[0]) > 0.05 or math.dist(c["poles"][-1], ends[1]) > 0.05:
            raise ValueError(f"splines at={i}: the first and last pole must be points[{i}] and the next point.")
        c["poles"][0], c["poles"][-1] = list(ends[0]), list(ends[1])
        curves[i] = c
    if n == 1 and curves:
        closed = shape_curve.sample(curves[0], 16)[1][:-1]
        flip = outline_moments([[*p, 0.0] for p in closed])[0] < 0
        c = shape_curve.reverse(curves[0]) if flip else curves[0]
        return [("spline", c)], abs(outline_moments([[*p, 0.0] for p in closed])[0])
    poly: list[list[float]] = []
    for i, p in enumerate(pts):
        poly += [[*q, 0.0] for q in shape_curve.sample(curves[i], 16)[1][:-1]] if i in curves else [p]
    area = outline_moments(poly)[0]
    order = [(pts[i], pts[(i + 1) % n], curves.get(i)) for i in range(n)]
    if area < 0:
        order = [([*q[:2], -p[2]], p, shape_curve.reverse(c) if c else None) for p, q, c in reversed(order)]
    segs: list[Seg] = []
    for p, q, c in order:
        if c:
            segs.append(("spline", c))
        elif abs(p[2]) < 1e-9:
            segs.append(("line", tuple(p[:2]), tuple(q[:2])))
        else:
            from .shape_geom import _arc
            m = _arc(p, q, p[2])[0]
            segs.append(("arc", m, tuple(p[:2]), tuple(q[:2])) if p[2] > 0 else ("arc_rev", m, tuple(q[:2]), tuple(p[:2])))
    return segs, abs(area)


def _spline(prof: Any, c: dict) -> Any:
    """BSplineCurves2d.Add from poles (2026-12-25, explore/spline_profile*_spike.py): ALL knots; weights only as a real
    double array; its keypoints 0 / 1 are the start and the end."""
    if len(c["poles"]) > 250:                                # a surface with more than 255 brings Solid Edge down: not tried here
        raise ValueError(f"the curve has {len(c['poles'])} poles: more than Solid Edge takes. Split it.")
    args: list[Any] = [c["degree"], len(c["poles"]), [v / 1000 for p in c["poles"] for v in p], c["knots"]]
    if c.get("weights"):
        import pythoncom
        from win32com.client import VARIANT
        args.append(VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, c["weights"]))
    return prof.BSplineCurves2d.Add(*args)


def add_segments(prof: Any, segs: list[Seg]) -> None:
    """Draw the segments in a profile and join them end to start."""
    from . import part as P
    k, objs = 1 / 1000, []
    for s in segs:
        if s[0] == "line":
            obj = prof.Lines2d.AddBy2Points(s[1][0] * k, s[1][1] * k, s[2][0] * k, s[2][1] * k)
            objs.append((obj, P.igLineStart, P.igLineEnd))
        elif s[0] == "spline":
            objs.append((_spline(prof, s[1]), P.igLineStart, P.igLineEnd))
        else:
            _, c, a, b = s
            obj = prof.Arcs2d.AddByCenterStartEnd(c[0] * k, c[1] * k, a[0] * k, a[1] * k, b[0] * k, b[1] * k)
            objs.append((obj, P.igArcStart, P.igArcEnd) if s[0] == "arc" else (obj, P.igArcEnd, P.igArcStart))
    rel = prof.Relations2d
    for i, (obj, _, end) in enumerate(objs if len(objs) > 1 else []):
        nobj, nstart, _ = objs[(i + 1) % len(objs)]
        rel.AddKeypoint(obj, end, nobj, nstart)


def draw_splines(doc: Any, plane: str, points_mm: list[list[float]], splines: list[dict], offset_mm: float = 0.0) -> dict:
    """Closed outline of true lines, arcs and exact B-splines, registered as a profile."""
    from . import part as P
    segs, area = spline_segments(points_mm, splines)
    rp, plane_desc = P.resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    try:
        add_segments(prof, segs)
    except Exception:
        safe(lambda: prof.Delete())
        raise
    info = P._register(doc, prof, plane_desc, len(segs))
    P._PROFILE_AREA[info["profile_id"]] = area
    count = lambda *kinds: sum(1 for s in segs if s[0] in kinds)                                        # noqa: E731
    info.update(lines=count("line"), arcs=count("arc", "arc_rev"), splines=count("spline"),
                expected_area_mm2=round(area, 3))
    return info


def draw_bulge(doc: Any, plane: str, points_mm: list[list[float]], offset_mm: float = 0.0) -> dict:
    """Closed outline of true lines + arcs from [a, b, bulge] vertices, registered as a profile."""
    from . import part as P
    segs, area, _ = bulge_segments(points_mm)
    rp, plane_desc = P.resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    try:
        add_segments(prof, segs)
    except Exception:
        safe(lambda: prof.Delete())
        raise
    info = P._register(doc, prof, plane_desc, len(segs))
    P._PROFILE_AREA[info["profile_id"]] = area
    info.update(lines=sum(1 for s in segs if s[0] == "line"), arcs=sum(1 for s in segs if s[0] != "line"),
                expected_area_mm2=round(area, 3))
    return info
