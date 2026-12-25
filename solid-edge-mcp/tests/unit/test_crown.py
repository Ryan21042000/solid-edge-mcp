"""Crowns over an outline (no Solid Edge), against membranes with a known answer: disc, ellipse, equal-sided triangle, rectangle,
long strip. The surfaces are looked at with nurbs, never with crown's own numbers."""
import functools
import itertools
import math

import pytest

from solid_edge_mcp.se import crown as C
from solid_edge_mcp.se import nurbs as N
from solid_edge_mcp.se.shape_geom import add, cross, dot, sub

FINE = 0.02                 # mm: what the module promises along the outline
SQUARE = 0.337657 / 0.0736713               # membrane over a square: slope at the middle of a side x side / height of the top


# ---- faces and outlines ------------------------------------------------------------
def closed(*pts):
    """Straight sides between points: one polyline each."""
    return [[list(p), list(q)] for p, q in zip(pts, pts[1:] + pts[:1])]


def oval(a, b, c=(0, 0, 0), x=(1, 0, 0), y=(0, 1, 0), n=180):
    """An ellipse in space as two half polylines."""
    at = lambda t: [m + a * math.cos(t) * i + b * math.sin(t) * j for m, i, j in zip(c, x, y)]                       # noqa: E731
    return [[at(math.pi * (k + i / n)) for i in range(n + 1)] for k in (0, 1)]


def flat_face(pt=(0, 0, 0), n=(0, 0, 1)):
    return {"kind": "plane", "pt": list(pt), "n": list(n)}


@functools.cache
def on_box(w, d, height, edge=0.0, margin=None):
    """The crown on a level face w x d about the origin, 50 up."""
    a, b = w / 2, d / 2
    return C.over(flat_face((0, 0, 50)), closed((-a, -b, 50), (a, -b, 50), (a, b, 50), (-a, b, 50)), height, edge, margin)


@functools.cache
def on_disc(r, height, edge=0.0):
    return C.over(flat_face(), oval(r, r), height, edge)


@functools.cache
def on_wall(r, wide, tall, height, out=1, edge=0.0):
    """The crown on an upright round wall about the z axis, `wide` along the arc. out = -1: a hollow one."""
    a = wide / r / 2
    ring = lambda z: [[r * math.cos(a * k / 60), r * math.sin(a * k / 60), z] for k in range(-60, 61)]               # noqa: E731
    low, up = ring(0), ring(tall)
    face = {"kind": "cylinder", "pt": [r, 0, tall / 2], "n": [out, 0, 0], "base": [0, 0, 0], "axis": [0, 0, 1], "r": r}
    return C.over(face, [low, [low[-1], up[-1]], up[::-1], [up[0], low[0]]], height, edge)


def spots(c, n=25):
    """Points all over the patch, its rim included."""
    s = c["surface"]
    u0, u1, v0, v1 = N.domain(s)
    return [N.point(s, u0 + (u1 - u0) * i / (n - 1), v0 + (v1 - v0) * j / (n - 1)) for i in range(n) for j in range(n)]


def miss(c, pts):
    """How far the farthest of these points is from the surface."""
    s = N.prepare(c["surface"])
    return max(N.closest(s, p)[3] for p in pts)


def between(p, q, n=24):
    return [[a + (b - a) * k / n for a, b in zip(p, q)] for k in range(n + 1)]


def membrane(w, d, x, y):
    """The known series over a rectangle about its middle, not normed (Timoshenko, torsion of a bar)."""
    return sum((-1) ** (n // 2) / n ** 3 * math.cos(n * math.pi * x / w) *
               (1 - math.cosh(n * math.pi * y / w) / math.cosh(n * math.pi * d / w / 2)) for n in range(1, 80, 2))


def bessel(x):
    return sum((x / 2) ** (2 * k) / math.factorial(k) ** 2 for k in range(50))


# ---- the shape inside the outline ----------------------------------------------------
def test_the_crown_over_a_disc_is_a_paraboloid():
    r, h = 200.0, 30.0
    for x, y, z in spots(on_disc(r, h), 41):
        if math.hypot(x, y) <= r:
            assert z == pytest.approx(-h * (x * x + y * y) / r ** 2, abs=0.005)


def test_a_round_face_that_leans_takes_the_same_paraboloid():
    r, h, c = 150.0, 22.0, (100.0, -50.0, 400.0)
    n, x, y = ([v / 3 for v in p] for p in ((1, 2, 2), (2, 1, -2), (-2, 2, -1)))
    crown = C.over(flat_face(c, n), oval(r, r, c, x, y), h)
    for p in spots(crown):
        deep = dot(sub(p, c), n)
        out = math.dist(add(p, n, -deep), c)
        if out <= r:
            assert deep == pytest.approx(-h * out ** 2 / r ** 2, abs=0.005)
    assert crown["peak"] == pytest.approx(c, abs=1e-3)


def test_the_crown_over_an_ellipse():
    a, b, h = 300.0, 150.0, 20.0
    for x, y, z in spots(C.over(flat_face(), oval(a, b), h), 41):
        if (x / a) ** 2 + (y / b) ** 2 <= 1:
            assert z == pytest.approx(-h * ((x / a) ** 2 + (y / b) ** 2), abs=0.005)


def test_the_crown_over_a_triangle_with_equal_sides():
    """Exact there: the product of the distances to the three sides."""
    side, h = 400.0, 25.0
    tall = side * math.sqrt(3) / 2
    crown = C.over(flat_face(), closed((0, 0, 0), (side, 0, 0), (side / 2, tall, 0)), h)
    inside = 0
    for x, y, z in spots(crown, 41):
        a, b, c = y, (math.sqrt(3) * x - y) / 2, (math.sqrt(3) * (side - x) - y) / 2
        if min(a, b, c) >= 0:
            inside += 1
            assert z == pytest.approx(h * (a * b * c / (tall / 3) ** 3 - 1), abs=0.01)
    assert inside > 300 and crown["peak"] == pytest.approx([side / 2, tall / 3, 0], abs=0.01)


@pytest.mark.parametrize("w, d, h", [(400.0, 400.0, 20.0), (600.0, 550.0, 25.0), (300.0, 1000.0, 20.0)])
def test_the_crown_over_a_rectangle_is_the_known_series(w, d, h):
    top = membrane(w, d, 0, 0)
    for x, y, z in spots(on_box(w, d, h)):
        if abs(x) <= w / 2 and abs(y) <= d / 2:
            assert z == pytest.approx(50 - h + h * membrane(w, d, x, y) / top, abs=0.02)


def test_a_square_crown_has_the_symmetry_of_the_square():
    s = N.prepare(on_box(400.0, 400.0, 20.0)["surface"])
    u0, u1, v0, v1 = N.domain(s)
    mid = (u0 + u1) / 2, (v0 + v1) / 2
    for a, b in ((37.0, 120.0), (199.0, 64.0), (150.0, 150.0), (0.0, 88.0)):
        z = [N.point(s, mid[0] + i, mid[1] + j)[2] for p, q in ((a, b), (b, a)) for i in (p, -p) for j in (q, -q)]
        assert max(z) - min(z) < 1e-3


def test_a_long_face_is_a_parabola_across_its_middle():
    for x, y, z in spots(on_box(2000.0, 100.0, 12.0), 41):
        if abs(x) < 700 and abs(y) <= 50:
            assert z == pytest.approx(50 - 12 * (y / 50) ** 2, abs=0.01)


@pytest.mark.parametrize("edge, half_way", [(0.0, 0.75), (384.0, 0.773), (153.5, 0.843), (76.8, 0.941)])
def test_an_edge_levels_the_middle(edge, half_way):
    """The same membrane pulled down everywhere by its own height: a Bessel function over a disc."""
    r, h, k = 200.0, 20.0, edge and math.log(10) / edge
    s = on_disc(r, h, edge)["surface"]
    u, v = sum(N.domain(s)[:2]) / 2, sum(N.domain(s)[2:]) / 2
    for out in (0.0, 0.25, 0.5, 0.75, 0.9, 1.0):
        want = 1 - out ** 2 if not edge else (1 - bessel(k * r * out) / bessel(k * r)) / (1 - 1 / bessel(k * r))
        assert N.point(s, u + r * out, v)[2] / h + 1 == pytest.approx(want, abs=0.012)
        assert N.point(s, u, v - r * out)[2] / h + 1 == pytest.approx(want, abs=0.012)
    assert N.point(s, u + r / 2, v)[2] / h + 1 == pytest.approx(half_way, abs=0.012)


def test_90_percent_of_the_height_is_reached_at_the_edge_distance():
    s = on_box(600.0, 500.0, 10.0, 40.0)["surface"]
    u, v = sum(N.domain(s)[:2]) / 2, sum(N.domain(s)[2:]) / 2
    for a, b in ((260, 0), (-260, 0), (0, 210), (0, -210)):
        assert N.point(s, u + a, v + b)[2] == pytest.approx(49, abs=0.03)
    with pytest.raises(ValueError, match="an edge of 2 mm is too small for a face of this size"):
        on_box(600.0, 500.0, 10.0, 2.0)


def test_the_order_and_direction_of_the_edges_do_not_matter():
    """The longest side comes first in both: it gives the direction of the knots."""
    pts = [(0, 0, 0), (620, 0, 0), (500, 300, 0), (130, 340, 0)]
    a, b, c, d = closed(*pts)
    first = C.over(flat_face(), [a, b, c, d], 1.5)
    C._solved.clear()
    other = C.over(flat_face(), [a, d[::-1], c, b[::-1]], 1.5)
    assert other["peak"] == pytest.approx(first["peak"], abs=1e-6)
    assert [x for p in other["surface"]["poles"] for x in p] == pytest.approx([x for p in first["surface"]["poles"] for x in p], abs=1e-5)


# ---- where it lies ---------------------------------------------------------------------
@pytest.mark.parametrize("w, d, height, edge", [(600.0, 550.0, 25.0, 0.0), (400.0, 350.0, 5.0, 96.0), (600.0, 130.0, 8.0, 0.0), (80.0, 60.0, 0.5, 0.0)])
def test_the_top_touches_the_face_and_nothing_sticks_out(w, d, height, edge):
    c = on_box(w, d, height, edge)
    z = [p[2] for p in spots(c, 41) if abs(p[0]) <= w / 2 and abs(p[1]) <= d / 2]
    assert max(z) <= 50 + 1e-6 and min(z) >= 50 - height - 0.05
    assert c["peak"][2] == pytest.approx(50) and miss(c, [c["peak"]]) < 1e-6


def sides(pts, z, n=16):
    """Points along the outline, at the height where the crown should have it."""
    return [q for a, b in closed(*pts) for q in between([*a[:2], z], [*b[:2], z], n)]


def seat(w, d):
    return [(0, 0, 0), (w, 0, 0), (w, d, 0), (0, d, 0)]


HEXAGON = [(300 * math.cos(math.pi * k / 3), 300 * math.sin(math.pi * k / 3), 0) for k in range(6)]


@pytest.mark.parametrize("pts, height, edge", [
    (seat(600, 550), 25.0, 0.0), (seat(600, 130), 8.0, 0.0), (seat(80, 60), 0.5, 0.0), ([(0, 0, 0), (500, 0, 0), (250, 433, 0)], 20.0, 0.0),
    (seat(600, 600), 40.0, 115.0), (HEXAGON, 20.0, 0.0), (seat(1600, 45), 10.0, 0.0), (seat(1600, 45), 10.0, 12.0)])
def test_the_outline_lies_on_the_crown(pts, height, edge):
    c = C.over(flat_face(), closed(*pts), height, edge, 20.0)
    assert miss(c, sides(pts, -height)) < FINE


def test_off_is_what_the_surface_really_misses():
    """Where the corners are blunt it is more than elsewhere."""
    c = C.over(flat_face(), closed(*HEXAGON), 20.0, 0.0, 20.0)
    assert c["off"] == pytest.approx(miss(c, sides(HEXAGON, -20.0, 30)), rel=0.3)


def test_the_surface_runs_on_past_the_outline_and_keeps_falling():
    r, h, margin = 200.0, 20.0, 45.0
    c = C.over(flat_face(), oval(r, r), h, 0.0, margin)
    pts = spots(c, 41)
    for k in (0, 1):
        assert min(p[k] for p in pts) == pytest.approx(-r - margin) and max(p[k] for p in pts) == pytest.approx(r + margin)
    s = c["surface"]
    u, v = sum(N.domain(s)[:2]) / 2, sum(N.domain(s)[2:]) / 2
    for turn in range(12):
        x, y = math.cos(turn * math.pi / 6), math.sin(turn * math.pi / 6)
        z = [N.point(s, u + (r + k) * x, v + (r + k) * y)[2] for k in (0, 15, 30, 45)]
        assert z == sorted(z, reverse=True)
        assert -1.3 * h * (2 * 45 / r + (45 / r) ** 2) < z[-1] + h < -0.7 * h * 2 * 45 / r   # a straight line ... the paraboloid


def test_round_walls_bulging_and_hollow():
    """Along a tall wall the crown is a parabola over the arc: its top on the old radius, its edges `height` inside the material."""
    r, wide, tall, h = 300.0, 200.0, 1200.0, 20.0
    for out in (1, -1):
        c = on_wall(r, wide, tall, h, out)
        assert math.hypot(*c["peak"][:2]) == pytest.approx(r) and miss(c, [c["peak"]]) < 0.002
        n = 0
        for x, y, z in spots(c, 41):
            arc = r * math.atan2(y, x)
            if abs(arc) <= wide / 2 and abs(z - tall / 2) < 150:
                n += 1
                assert math.hypot(x, y) == pytest.approx(r - out * h * (2 * arc / wide) ** 2, abs=0.05)
        assert n > 100


def test_half_a_turn_of_a_wall():
    """On a cylinder the surface is no exact copy: the outline is still met and nothing sticks out."""
    r, h = 250.0, 10.0
    c = on_wall(r, math.pi * r, 200.0, h)
    ring = [[(r - h) * math.cos(a), (r - h) * math.sin(a), z] for z in (0.0, 200.0) for a in (math.pi * (k / 20 - 0.5) for k in range(21))]
    assert miss(c, ring) < 0.03
    assert max(math.hypot(x, y) for x, y, z in spots(c, 41) if 0 <= z <= 200 and x >= 0) < r + 0.002


# ---- how steep it is at the outline ------------------------------------------------------
def test_tilt_at_the_outline():
    disc, box = on_disc(200.0, 30.0), on_box(400.0, 400.0, 20.0)
    for a in (0.0, 1.0, 4.0):
        assert disc["tilt"]([200 * math.cos(a), 200 * math.sin(a), 0]) == pytest.approx(math.atan(2 * 30 / 200), abs=2e-4)
    for p in ((200, 0), (-200, 0), (0, 200), (0, -200)):
        assert box["tilt"]([*p, 30]) == pytest.approx(math.atan(SQUARE * 20 / 400), abs=1e-3)
    assert box["tilt"]([200, 200, 30]) == pytest.approx(0, abs=0.01)                 # in a corner the crown runs out level


@pytest.mark.parametrize("out", [1, -1])
def test_tilt_on_a_round_wall_is_the_angle_between_the_normals(out):
    r, wide, h = 300.0, 200.0, 20.0
    c, a = on_wall(r, wide, 1200.0, h, out), wide / 2 / r
    p = [(r - out * h) * math.cos(a), (r - out * h) * math.sin(a), 600.0]
    assert c["tilt"](p) == pytest.approx(math.atan(4 * h / wide * r / (r - out * h)), abs=1e-3)
    u, v = N.closest(c["surface"], p)[:2]
    n = N.normal(c["surface"], u, v)
    assert c["tilt"](p) == pytest.approx(math.acos(abs(n[0] * math.cos(a) + n[1] * math.sin(a))), abs=1e-3)


def test_bend_is_the_curvature_of_the_middle():
    assert on_disc(200.0, 30.0)["bend"] == pytest.approx(2 * 30 / 200 ** 2, rel=0.06)
    assert on_box(2000.0, 100.0, 12.0)["bend"] == pytest.approx(8 * 12 / 100 ** 2, rel=0.05)


# ---- spline values ------------------------------------------------------------------------
def test_spline_values_and_slopes_against_the_definition():
    t = [0.0] * 5 + [1.0, 2.5, 3.0] + [4.0] * 5

    def value(i, k, x):
        if k == 1:
            return float(t[i] <= x < t[i + 1])
        a, b = t[i + k - 1] - t[i], t[i + k] - t[i + 1]
        return ((x - t[i]) / a * value(i, k - 1, x) if a else 0.0) + ((t[i + k] - x) / b * value(i + 1, k - 1, x) if b else 0.0)
    xs, e = [0.3, 1.7, 2.6, 3.9], 1e-5
    got, slope = C.basis(t, 5, xs), C.basis(t, 5, xs, 1)
    for (j, x), i in itertools.product(enumerate(xs), range(8)):
        assert got[j][i] == pytest.approx(value(i, 5, x), abs=1e-12)
        assert slope[j][i] == pytest.approx((value(i, 5, x + e) - value(i, 5, x - e)) / (2 * e), abs=1e-6)
    assert C.basis(t, 5, [0.0, 4.0]).sum(1) == pytest.approx([1, 1])


# ---- refusals ----------------------------------------------------------------------------------
def test_refused_faces():
    for kind, says in (("cone", "the face is a cone: only flat, cylindrical and free-form"), ("other", "no numbers for this free-form face")):
        with pytest.raises(ValueError, match=says):
            C.over({**flat_face(), "kind": kind}, closed((0, 0, 0), (100, 0, 0), (0, 100, 0)), 5.0)
    hairline = [(0, 0, 0), (600, 0, 0), (600, 2, 0), (2, 2, 0), (2, 550, 0), (0, 550, 0)]
    with pytest.raises(ValueError, match="too narrow for a crown"):
        C.over(flat_face(), closed(*hairline), 0.1)


def test_refused_on_round_walls():
    with pytest.raises(ValueError, match=r"a crown of 46 mm reaches the axis of the face \(radius 50 mm\)"):
        on_wall(50.0, 100.0, 80.0, 46.0)
    assert on_wall(5.0, 10.0, 8.0, 4.6, -1)["surface"]                              # hollow: away from the axis
    with pytest.raises(ValueError, match="runs all the way round"):
        on_wall(100.0, math.radians(310) * 100, 80.0, 5.0)


# ---- found by trying odd shapes (2026-12-25) ---------------------------------------------------------
def test_an_inward_corner_lies_on_the_crown():
    ell = [(0, 0, 0), (600, 0, 0), (600, 250, 0), (250, 250, 0), (250, 600, 0), (0, 600, 0)]
    c = C.over(flat_face(), closed(*ell), 20.0)
    assert miss(c, [[250, 250, -20]]) < 0.1 and miss(c, sides(ell, -20.0)) < 0.1


def test_off_sees_the_short_ends_of_a_long_face():
    c = on_box(1500.0, 60.0, 8.0, 23.0, 15.0)
    assert miss(c, between([750, -30, 42], [750, 30, 42], 48)) <= max(FINE, 1.5 * c["off"])


@pytest.mark.parametrize("w, d, edge", [(2000.0, 100.0, 19.0), (1800.0, 60.0, 15.0)])
def test_a_long_crown_has_a_level_ridge(w, d, edge):
    """100 mm from its ends the exact one is level within 0.001 mm."""
    s = on_box(w, d, 10.0, edge)["surface"]
    u0, u1, v0, v1 = N.domain(s)
    ridge = [N.point(s, u0 + (u1 - u0) * k / 400, (v0 + v1) / 2) for k in range(401)]
    z = [p[2] for p in ridge if abs(p[0]) < w / 2 - 100]
    assert max(z) - min(z) < 0.02


def test_a_lower_crown_before_changes_nothing():
    """The same face a metre away has not been seen before."""
    there = [(x + 1000, y, z) for x, y, z in HEXAGON]
    C.over(flat_face(), closed(*HEXAGON), 1.0, 0.0, 10.0)
    again, fresh = (C.over(flat_face(), closed(*pts), 40.0, 0.0, 10.0) for pts in (HEXAGON, there))
    assert again["off"] == pytest.approx(fresh["off"], rel=0.05)


def test_two_outlines_through_the_same_points():
    """A square with a notch from the right, then with the same notch from the back."""
    a, b, c, d, m = (0, 0, 0), (400, 0, 0), (400, 400, 0), (0, 400, 0), (200, 200, 0)
    C.over(flat_face(), closed(a, b, m, c, d), 20.0)
    assert miss(C.over(flat_face(), closed(a, b, c, m, d), 20.0), [[400, 300, -20]]) < 0.1


def test_tilt_where_the_surface_ends_at_the_outline():
    c = on_box(400.0, 400.0, 20.0, 0.0, 0.0)
    assert [c["tilt"]([*p, 30]) for p in ((-200, 0), (200, 0))] == pytest.approx([math.atan(SQUARE * 20 / 400)] * 2, abs=1e-3)


@pytest.mark.parametrize("edge", [12, 25, 60])
def test_a_narrow_edge_falls_off_as_it_says_and_the_middle_is_level(edge):
    """Along a straight side far from the corners: 1 - 10^(-x / edge)."""
    fld = C.best_field(closed((0, 0), (600, 0), (600, 550), (0, 550)), edge, 20.0, 25.0)
    got = C.values(fld, [[300, x] for x in (edge / 2, edge, 2 * edge)])
    assert got == pytest.approx([1 - 10 ** -x for x in (0.5, 1, 2)], abs=0.006)
    assert C.values(fld, [[x, 275] for x in (150, 300, 450)]) == pytest.approx([1, 1, 1], abs=0.006)


def test_an_edge_too_small_for_the_face_is_refused():
    with pytest.raises(ValueError, match="an edge of 2 mm is too small for a face of this size: try 3.2 mm or more"):
        C.best_field(closed((0, 0), (600, 0), (600, 550), (0, 550)), 2, 20.0, 25.0)
