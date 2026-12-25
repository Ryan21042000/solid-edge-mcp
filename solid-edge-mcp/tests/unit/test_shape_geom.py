"""read_shape / compare_shapes geometry on synthetic solids (no Solid Edge)."""
import asyncio
import itertools
import math

import pytest
import pythoncom

from solid_edge_mcp import server
from solid_edge_mcp.se import shape_geom as G
from solid_edge_mcp.se import shape_read
from solid_edge_mcp.se.sketch_exact import bulge_segments
from solid_edge_mcp.tools import batch

Q = math.tan(math.pi / 8)       # bulge of a quarter circle


class Solid:
    """A tiny boundary model: prisms, frustums and turned parts with round holes from a flat side."""

    def __init__(self):
        self.faces, self.edges, self.ids = [], {}, itertools.count(1)

    def face(self, kind, pt, n, area, **k):
        f = {"id": next(self.ids), "kind": kind, "pt": list(pt), "n": list(n), "area": area, "edges": [],
             "samples": [], "sweep": 0.0, **k}
        self.faces.append(f)
        return f

    def edge(self, kind, pts, *faces, **k):
        e = {"id": next(self.ids), "kind": kind, "pts": [list(p) for p in pts], "faces": [f["id"] for f in faces],
             "closed": math.dist(pts[0], pts[-1]) < 1e-6, **k}
        self.edges[e["id"]] = e
        for f in faces:
            f["edges"].append(e["id"])

    def ring(self, c, r, *faces):
        pts = [(c[0] + r * math.cos(a), c[1] + r * math.sin(a), c[2]) for a in (2 * math.pi * i / 32 for i in range(33))]
        self.edge("circle", pts, *faces, center=list(c), axis=[0, 0, 1], r=r)

    def prism(self, pts, a, b, top=None):
        """Outline [x, y, bulge] from z a to b; top = another outline with the same corners (taper, lines only)."""
        pts = [[*p, 0.0][:3] for p in pts]
        up = [[*p, 0.0][:3] for p in (top or pts)]
        area = G.outline_moments(pts)[0]
        lo = self.face("plane", (pts[0][0], pts[0][1], a), (0, 0, -1), area)
        hi = self.face("plane", (up[0][0], up[0][1], b), (0, 0, 1), G.outline_moments(up)[0])
        n, sides = len(pts), []
        for p, q, u, v in zip(pts, pts[1:] + pts[:1], up, up[1:] + up[:1]):
            if abs(p[2]) < 1e-9:
                nrm = G.unit(G.cross(G.sub([*q[:2], a], [*p[:2], a]), G.sub([*u[:2], b], [*p[:2], a])))
                mid = [(p[0] + q[0] + u[0] + v[0]) / 4, (p[1] + q[1] + u[1] + v[1]) / 4, (a + b) / 2]
                f = self.face("plane", mid, nrm, math.dist(p[:2], q[:2]) * (b - a))
                self.edge("line", [(*p[:2], a), (*q[:2], a)], lo, f)
                self.edge("line", [(*u[:2], b), (*v[:2], b)], hi, f)
            else:
                c, r, s = G._arc(p, q, p[2])
                a0 = math.atan2(p[1] - c[1], p[0] - c[0])
                ang = [a0 + s * i / 8 for i in range(9)]
                sg = 1 if s > 0 else -1
                smp = [((c[0] + r * math.cos(t), c[1] + r * math.sin(t), z), (sg * math.cos(t), sg * math.sin(t), 0))
                       for t in ang for z in (a, b)]
                f = self.face("cylinder", (c[0] + r * math.cos(ang[4]), c[1] + r * math.sin(ang[4]), (a + b) / 2),
                              (sg * math.cos(ang[4]), sg * math.sin(ang[4]), 0), abs(s) * r * (b - a),
                              base=[*c, 0.0], axis=[0, 0, 1], r=r, samples=smp, sweep=abs(s))
                for z, cap in ((a, lo), (b, hi)):
                    self.edge("circle", [(c[0] + r * math.cos(t), c[1] + r * math.sin(t), z) for t in ang], cap, f,
                              center=[*c, z], axis=[0, 0, 1], r=r)
            sides.append(f)
        for i in range(n):
            self.edge("line", [(*pts[i][:2], a), (*up[i][:2], b)], sides[i - 1], sides[i])
        self.lo, self.hi, self.a, self.b = lo, hi, a, b
        return self

    def bore(self, x, y, r, z0, z1, top, bottom, kind_r=None):
        r1 = r if kind_r is None else kind_r
        smp = [((x + (r if z == z0 else r1) * math.cos(t), y + (r if z == z0 else r1) * math.sin(t), z),
                (-math.cos(t), -math.sin(t), 0)) for t in (2 * math.pi * i / 12 for i in range(13)) for z in (z0, z1)]
        rm = (r + r1) / 2
        f = self.face("cylinder" if r1 == r else "cone", (x + rm, y, (z0 + z1) / 2), (-1, 0, 0),
                      2 * math.pi * rm * abs(z1 - z0), base=[x, y, z0], axis=[0, 0, 1], r=r,
                      samples=smp, sweep=2 * math.pi, r2=math.degrees(math.atan2(abs(r - r1), abs(z1 - z0))))
        self.ring((x, y, z0), r, f, bottom)
        self.ring((x, y, z1), r1, f, top)
        return f

    def hole(self, x, y, d, depth=None, cbore=None):
        """From the top: through, or blind with a flat floor; cbore = (diameter, depth)."""
        t = self.b
        top = self.hi
        if cbore:
            step = self.face("plane", (x, y, t - cbore[1]), (0, 0, 1), math.pi / 4 * (cbore[0] ** 2 - d ** 2))
            self.bore(x, y, cbore[0] / 2, t - cbore[1], t, top, step)
            t, top = t - cbore[1], step
        z = self.a if depth is None else self.b - depth
        floor = self.lo if depth is None else self.face("plane", (x, y, z), (0, 0, 1), math.pi / 4 * d * d)
        self.bore(x, y, d / 2, z, t, top, floor)
        return self

    def box(self):
        return G.piece_box(self.faces, self.edges)

    def side(self):
        return {"faces": self.faces, "box": self.box()}


RECT = [[0, 0], [100, 0], [100, 60], [0, 60]]


def read(s, volume):
    return G.best_reading(s.faces, s.edges, volume)


def test_outline_area_and_centroid_with_arcs():
    a, ma, mb = G.outline_moments([[-1, 0, 1.0], [1, 0, 1.0]])
    assert abs(a) == pytest.approx(math.pi)
    half = G.outline_moments([[-1, 0, 0.0], [1, 0, 1.0]])
    assert half[0] == pytest.approx(math.pi / 2)
    assert half[2] / half[0] == pytest.approx(4 / (3 * math.pi))


@pytest.mark.parametrize("deg", [30, 90, 179, 270, -90, -200])
def test_bulge_through_gives_the_same_arc_back(deg):
    s = math.radians(deg)
    pt = lambda t: (5 + 3 * math.cos(t), 2 + 3 * math.sin(t))
    b = G.bulge_through(pt(0.4), pt(0.4 + s * 0.3), pt(0.4 + s))
    c, r, sweep = G._arc(pt(0.4), pt(0.4 + s), b)
    assert (c[0], c[1], r, sweep) == pytest.approx((5, 2, 3, s))


def test_bulge_segments_turn_clockwise_outlines_around():
    cw = [[0, 0, 0], [0, 60, 0], [90, 60, -Q], [100, 50, 0], [100, 0, 0]]
    segs, area, pts = bulge_segments(cw)
    assert area == pytest.approx(6000 - 100 * (1 - math.pi / 4))
    assert [s[0] for s in segs].count("arc") == 1 and G.outline_moments(pts)[0] > 0


def test_box_and_box_with_split_side():
    r = read(Solid().prism(RECT, 0, 20), 120000)
    assert r["complete"] and G.describe(r["layers"][0]["loops"][0]["pts"])["shape"] == "rectangle"
    r = read(Solid().prism([[0, 0], [40, 0], [100, 0], [100, 60], [0, 60]], 0, 20), 120000)
    assert r["complete"] and len(r["layers"][0]["loops"][0]["pts"]) == 4


def test_named_shapes():
    hexa = [[10 * math.cos(math.radians(60 * i)), 10 * math.sin(math.radians(60 * i))] for i in range(6)]
    d = G.describe([[*p, 0.0] for p in hexa])
    assert d["shape"] == "regular 6-gon" and d["across_flats"] == pytest.approx(10 * math.sqrt(3))
    assert G.describe([[0, 0, 0], [30, 0, 1.0], [30, 10, 0], [0, 10, 1.0]])["shape"] == "slot"
    assert G.describe([[0, 0, 1.0], [10, 0, 1.0]]) == {"shape": "circle", "diameter": 10, "center": [5, 0]}
    turned = [[*(p[0] * .8 - p[1] * .6, p[0] * .6 + p[1] * .8), 0.0] for p in RECT]
    assert G.describe(turned)["shape"] == "rectangle, turned"


def test_rounded_corner_panel_with_holes():
    pts = [[0, 0, 0], [100, 0, 0], [100, 50, Q], [90, 60, 0], [0, 60, 0]]
    s = Solid().prism(pts, 0, 20).hole(20, 20, 8).hole(50, 20, 8, depth=12).hole(70, 20, 6, cbore=(12, 5))
    area = 6000 - 100 * (1 - math.pi / 4)
    vol = area * 20 - math.pi * 16 * 32 - math.pi * (9 * 15 + 36 * 5)
    r = read(s, vol)
    assert r["complete"] and r["explained_pct"] == pytest.approx(100)
    assert len(r["layers"]) == 1 and len(r["holes"]) == 3
    by = {round(h["start"][0]): h for h in r["holes"]}
    assert by[20]["through"] and not by[50]["through"] and by[50]["parts"][0]["to"] == pytest.approx(12)
    assert by[50]["axis"] == [0, 0, -1]
    assert [p["d1"] for p in by[70]["parts"]] == [12, 6] and by[70]["through"]


def test_taper_becomes_a_loft():
    top = [[30, 20], [70, 20], [70, 40], [30, 40]]
    s = Solid().prism(RECT, 0, 50, top=top)
    vol = (6000 + 4 * 70 * 40 + 800) * 50 / 6
    r = read(s, vol)
    assert r["complete"] and r["layers"][0]["type"] == "taper"
    steps, missing = G.build_steps_for(r, "T")
    assert [x["tool"] for x in steps] == ["add_body", "sketch_from_points", "sketch_from_points", "loft"] and not missing
    assert steps[3]["profile_ids"] == ["$2.profile_id", "$3.profile_id"]


def test_wrong_volume_is_never_complete():
    r = read(Solid().prism(RECT, 0, 20), 120500)
    assert not r["complete"] and not r["unresolved"]


def test_steps_are_valid_tool_calls():
    s = Solid().prism(RECT, 5, 20).hole(20, 20, 8).hole(70, 20, 6, cbore=(12, 5))
    r = read(s, 90000 - math.pi * 16 * 15 - math.pi * (9 * 10 + 36 * 5))
    steps, missing = G.build_steps_for(r, "B", (1, 2, 3))
    assert r["complete"] and not missing
    schemas = asyncio.run(batch._schemas())
    _, problems = batch._prepare(steps, "Part1", "mm", schemas)
    assert not problems
    assert steps[1]["offset"] == 8 and steps[1]["points"][0] in ([1, 2], [101, 2], [101, 62], [1, 62])


def test_revolve_steps_keep_the_arc_on_the_right_side():
    """Half-round rim (outward) on every model axis: the revolved volume must be the pad's, not the cove's."""
    prof = {"profile": [[10, 0, 1.0], [10, 4, 0.0]]}
    out = G.turned_outline(prof)
    want = 2 * math.pi * G.outline_moments(out)[1]
    assert want > math.pi * 100 * 4
    for w in ((0, 0, 1), (0, -1, 0), (1, 0, 0), (0, 1, 0)):
        st = G._revolve([50, 60, 70], w, out)
        pts = [[*p, 0.0][:3] for p in st["points"]]
        area, ma, mb = G.outline_moments(pts)
        a, b = st["axis"]
        d = abs((b[0] - a[0]) * (mb / area - a[1]) - (b[1] - a[1]) * (ma / area - a[0])) / math.dist(a, b)
        assert 2 * math.pi * abs(area) * d == pytest.approx(want), w


def test_identical_pieces_are_found_once():
    s = Solid().prism(RECT, 0, 20)
    s.prism([[p[0] + 200, p[1]] for p in RECT], 0, 20)
    s.prism([[0, 200], [50, 200], [50, 230], [0, 230]], 0, 20)
    g = G.group_identical(G.split_pieces(s.faces, s.edges), s.edges)
    assert [len(x["at"]) for x in g] == [2, 1] and g[0]["at"][1] == pytest.approx([200, 0, 0])


ELL = [[0, 0], [100, 0], [100, 20], [30, 20], [30, 60], [0, 60]]


def test_compare_same_moved_turned_mirrored():
    a = Solid().prism(ELL, 0, 20).hole(80, 10, 6, depth=5)
    moved = Solid().prism([[x + 7, y - 3] for x, y in ELL], 11, 31).hole(87, 7, 6, depth=5)
    r = G.compare(a.side(), moved.side())
    assert r["bad"] == 0 and r["plain"]
    turned = Solid().prism([[-y, x] for x, y in ELL], 0, 20).hole(-10, 80, 6, depth=5)
    r = G.compare(a.side(), turned.side())
    assert r["bad"] == 0 and not r["plain"] and r["det"] == 1
    mirrored = Solid().prism([[-x, y] for x, y in ELL][::-1], 0, 20).hole(-80, 10, 6, depth=5)
    r = G.compare(a.side(), mirrored.side())
    assert r["bad"] == 0 and r["det"] == -1


def test_compare_finds_the_changed_hole():
    a = Solid().prism(ELL, 0, 20).hole(80, 10, 6)
    b = Solid().prism(ELL, 0, 20).hole(80, 10, 6.5)
    r = G.compare(a.side(), b.side())
    assert {s["kind"] for s in r["only_a"]} == {"cylinder"} and r["only_b"][0]["size"] == [3.25]


def test_compare_ignores_split_faces():
    a = Solid().prism(RECT, 0, 20)
    b = Solid().prism([[0, 0], [40, 0], [100, 0], [100, 60], [0, 60]], 0, 20)
    assert G.compare(a.side(), b.side())["bad"] == 0


def test_tools_say_how_to_copy_a_body():
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    assert "compare_shapes" in tools["read_shape"].description


# ---- balls, circles in space -------------------------------------------------------
def test_circle_through_three_points_in_space():
    c, ax, r = (10.0, -4.0, 7.0), G.unit([1, 2, 3]), 0.35
    u = G.unit(G.cross(ax, (0, 0, 1)))
    v = G.cross(ax, u)
    at = lambda a: [c[i] + r * (math.cos(a) * u[i] + math.sin(a) * v[i]) for i in range(3)]             # noqa: E731
    c2, ax2, r2 = G.circle_through(at(0.1), at(0.9), at(1.7))
    assert math.dist(c, c2) < 1e-9 and abs(r - r2) < 1e-9 and G.parallel(ax, ax2)


@pytest.mark.parametrize("turn, tube, start", [(2 * math.pi, math.pi / 2, 0.3), (math.pi / 2, math.pi, -1.0), (0.4, 2 * math.pi, 0.0)])
def test_a_ring_face_is_read_from_its_points_when_solid_edge_has_no_data(turn, tube, start):
    class NoData:
        def GetTorusData(self, a, b):
            raise pythoncom.com_error(-2147352567, "Exception occurred.", None, None)
    ax = G.unit([0.2, 0.5, 0.8])
    u = G.unit(G.cross(ax, (1, 0, 0)))
    v, c = G.cross(ax, u), [12, -7, 30]
    pts = []
    for a, b in ((turn * i / 6, start + tube * j / 6) for i in range(7) for j in range(7)):
        out = G.add([math.cos(a) * x for x in u], v, math.sin(a))
        pts.append(G.add(G.add(c, out, 50 + 6 * math.cos(b)), ax, 6 * math.sin(b)))
    base, axis, r, r2 = shape_read._torus(NoData(), pts)
    assert base == pytest.approx(c) and G.parallel(axis, ax) and (r, r2) == pytest.approx((50, 6))


def ball_cap(r=8.0, low=5.0):
    """The rounded top of a button: a ball about the origin above z = low. Its parameter box covers the whole ball."""
    smp, on = [], []
    for lat in range(-90, 91, 30):
        for lon in range(0, 360, 45):
            n = [math.cos(math.radians(lat)) * math.cos(math.radians(lon)),
                 math.cos(math.radians(lat)) * math.sin(math.radians(lon)), math.sin(math.radians(lat))]
            smp.append(([r * k for k in n], n))
            on.append(r * n[2] > low)
    k = math.sqrt(r * r - low * low)
    ring = [[k * math.cos(a), k * math.sin(a), low] for a in (2 * math.pi * i / 32 for i in range(33))]
    f = {"id": 1, "kind": "sphere", "pt": [0.0, 0.0, r], "n": [0, 0, 1], "area": 1.0, "edges": [2], "samples": smp, "on": on,
         "sweep": 0.0, "base": [0.0, 0.0, 0.0], "axis": [0, 0, 1], "r": r}
    return f, {2: {"id": 2, "kind": "circle", "pts": ring, "faces": [1], "closed": True, "center": [0.0, 0.0, low],
                   "axis": [0, 0, 1], "r": k}}


def test_a_ball_cap_is_measured_where_it_is_and_no_further():
    f, es = ball_cap()
    lo, hi = G.piece_box([f], es)
    k = math.sqrt(39)
    assert lo == pytest.approx([-k, -k, 5.0]) and hi == pytest.approx([k, k, 8.0])
    assert all(p[2] > 5.0 for p, _ in G.on_face(f))
