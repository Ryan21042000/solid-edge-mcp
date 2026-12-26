"""The surface behind a face as P(u, v) (no Solid Edge), against a plane, a cylinder, and a ring surface written down exactly as a rational
B-spline: its points, normals and mean curvature are known everywhere."""
import math

import numpy as np
import pytest

from solid_edge_mcp.se.sheet import Sheet

R, r = 200.0, 60.0          # the ring: middle circle, tube


# ---- faces ---------------------------------------------------------------------------
def on_ring(a, t):
    """The point at the angle a around the ring and t around its tube."""
    return [(R + r * math.cos(t)) * math.cos(a), (R + r * math.cos(t)) * math.sin(a), r * math.sin(t)]


def out_of_ring(a, t):
    return [math.cos(t) * math.cos(a), math.cos(t) * math.sin(a), math.sin(t)]


def quarters(n, start=0.0):
    """n quarters of the unit circle as rational poles (x, y, weight), and their knots."""
    c = math.cos(math.pi / 4)
    poles = [(math.cos(a) / w, math.sin(a) / w, w) for i in range(2 * n + 1) for a, w in [(start + i * math.pi / 4, c if i % 2 else 1.0)]]
    return poles, [0.0] * 3 + [i / n for i in range(1, n) for _ in (0, 1)] + [1.0] * 3


def ring_surface(turned=False):
    """All around the z axis, the outer quarter of the tube. turned: u and v change places."""
    (pa, ka), (pt, kt) = quarters(4), quarters(1, -math.pi / 4)
    rows = [[([(R + r * c) * x, (R + r * c) * y, r * s], w * q) for x, y, w in pa] for c, s, q in pt]
    if turned:
        rows, ka, kt = [list(x) for x in zip(*rows)], kt, ka
    flat = [x for row in rows for x in row]
    return {"ou": 3, "ov": 3, "nu": len(rows[0]), "nv": len(rows), "ku": ka, "kv": kt, "poles": [p for p, _ in flat], "w": [w for _, w in flat]}


def edges(point, a0, a1, t0, t1, n=24):
    """The four sides of a patch as polylines."""
    a, t = np.linspace(a0, a1, n + 1), np.linspace(t0, t1, n + 1)
    return [[point(x, t0) for x in a], [point(a1, x) for x in t], [point(x, t1) for x in a[::-1]], [point(a0, x) for x in t[::-1]]]


def ring_face(a0, a1, side=1, turned=False):
    lines = edges(on_ring, a0, a1, -0.6, 0.6)
    m = (a0 + a1) / 2
    return Sheet({"kind": "other", "nurbs": ring_surface(turned), "pt": on_ring(m, 0.1), "n": [side * x for x in out_of_ring(m, 0.1)]}, lines), lines


def wall(a0, a1, side=1):
    """A face on an upright cylinder about (10, 20): side -1 = the wall of a hole."""
    point = lambda a, z: [10 + 80 * math.cos(a), 20 + 80 * math.sin(a), z]                                          # noqa: E731
    m, lines = (a0 + a1) / 2, edges(point, a0, a1, 5, 305)
    face = {"kind": "cylinder", "pt": point(m, 100), "n": [side * math.cos(m), side * math.sin(m), 0], "base": [10, 20, 0], "axis": [0, 0, 2], "r": 80}
    return Sheet(face, lines), lines, point


def inside(a0, a1, n=40):
    g = np.random.default_rng(1)
    return list(zip(g.uniform(a0, a1, n), g.uniform(-0.6, 0.6, n)))


def slopes(f, q, h):
    """Numeric derivatives of f(u, v) along u and v."""
    return [(f(q + d) - f(q - d)) / (2 * h) for d in ([h, 0.0], [0.0, h])]


# ---- flat faces -------------------------------------------------------------------------
def test_on_a_flat_face_u_and_v_are_lengths_with_u_along_the_longest_side():
    m = np.array([[2, 1, 2], [-2, 2, 1], [-1, -2, 2]]) / 3                    # its rows: along, across, out
    corners = np.array([[0, 0], [300, 0], [300, 100], [0, 100]]) @ m[:2]
    lines = [[p, q] for p, q in zip(corners, np.roll(corners, -1, 0))]
    s = Sheet({"kind": "plane", "pt": [0, 0, 0], "n": (5 * m[2]).tolist()}, lines)
    q = np.array([[10, 20], [310, -40], [0, 0.5]])
    p, a, b = s.at(q)
    assert abs(a @ m[0]) == pytest.approx(np.ones(3)) and np.cross(a, b) == pytest.approx(np.tile(m[2], (3, 1)))
    assert s.uv(p) == pytest.approx(q) and np.linalg.norm(p[0] - p[1]) == pytest.approx(math.hypot(300, 60))
    assert s.out(q) == pytest.approx(np.tile(m[2], (3, 1))) and s.terms(q) is None and s.around == 0


# ---- cylinders -----------------------------------------------------------------------------
@pytest.mark.parametrize("a0, a1", [(-0.5, 0.9), (2.5, 4.4)])
@pytest.mark.parametrize("side", [1, -1])
def test_on_a_round_wall_u_is_the_way_around(a0, a1, side):
    """The second one lies across the far side, where angles jump from 180 to -180 degrees."""
    s, lines, point = wall(a0, a1, side)
    m = (a0 + a1) / 2
    p = np.array([point(m + 0.3, 50), point(m - 0.6, 200)])
    q = s.uv(p)
    assert abs(q[0] - q[1]) == pytest.approx([0.9 * 80, 150]) and s.at(q)[0] == pytest.approx(p)
    assert s.out(q) == pytest.approx(side * np.array([[math.cos(m + x), math.sin(m + x), 0] for x in (0.3, -0.6)]))
    for got, want in zip(s.at(q)[1:], slopes(lambda x: s.at(x)[0], q, 1e-3)):
        assert got == pytest.approx(want, abs=1e-6)
    two = np.concatenate(s.outline(lines))
    assert np.ptp(two, axis=0) == pytest.approx([(a1 - a0) * 80, 300]) and abs(two[:, 0].mean()) < 1


# ---- free-form faces ---------------------------------------------------------------------------
@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("a0, a1", [(0.2, 1.2), (-0.5, 0.5), (3.0, 5.5)])
def test_points_slopes_and_normals_on_a_ring_surface(a0, a1, side):
    s, _ = ring_face(a0, a1, side)
    p = np.array([on_ring(a, t) for a, t in inside(a0, a1)])
    q = s.uv(p)
    back, a, b = s.at(q)
    assert back == pytest.approx(p, abs=1e-6)
    assert s.out(q) == pytest.approx(side * np.array([out_of_ring(a, t) for a, t in inside(a0, a1)]), abs=1e-6)
    clear = (abs(q[:, 0] % s.around) > 0.01)                                 # not across the seam
    for got, want in zip((a, b), slopes(lambda x: s.at(x)[0], q[clear], 1e-3)):
        assert got[clear] == pytest.approx(want, abs=1e-5)
    assert np.linalg.norm(a, axis=1).mean() == pytest.approx(1, abs=0.1) and np.linalg.norm(b, axis=1).mean() == pytest.approx(1, abs=0.1)


@pytest.mark.parametrize("a0, a1", [(0.2, 1.2), (-0.5, 0.5), (3.0, 5.5), (-1.6, 0.0), (0.0, 5.0)])
def test_the_outline_of_a_part_of_a_ring_comes_in_one_piece(a0, a1):
    s, lines = ring_face(a0, a1)
    two = s.outline(lines)
    assert max(np.linalg.norm(np.diff(t, axis=0), axis=1).max() for t in two) < 1.3 * (a1 - a0) / 24 * (R + r)
    assert np.concatenate([s.at(t)[0] for t in two]) == pytest.approx(np.concatenate(lines), abs=1e-6)
    assert np.ptp(np.concatenate(two)[:, 0]) == pytest.approx(s.around * (a1 - a0) / (2 * math.pi), rel=0.03)


def test_the_own_laplacian_of_a_surface_makes_its_place_the_mean_curvature():
    """The Laplacian of P is -(1/r + cos t / (R + r cos t)) times the normal, on every surface in this way."""
    s, _ = ring_face(0.2, 1.2)
    at = inside(0.25, 1.15)
    q, h = s.uv([on_ring(a, t) for a, t in at]), 0.05
    f = lambda i, j: s.at(q + [i * h, j * h])[0]                                                                       # noqa: E731
    uu, vv = (f(1, 0) - 2 * f(0, 0) + f(-1, 0)) / h ** 2, (f(0, 1) - 2 * f(0, 0) + f(0, -1)) / h ** 2
    uv = (f(1, 1) - f(1, -1) - f(-1, 1) + f(-1, -1)) / (4 * h * h)
    got = sum(c[:, None] * d for c, d in zip(s.terms(q), (uu, uv, vv, *s.at(q)[1:])))
    want = [[-(1 / r + math.cos(t) / (R + r * math.cos(t))) * x for x in out_of_ring(a, t)] for a, t in at]
    assert got == pytest.approx(np.array(want), abs=1e-6)


def test_the_own_laplacian_where_u_and_v_are_not_square_to_each_other():
    """A flat face given as a crooked four-sided patch: there x x has the Laplacian 2, x y has 0, x and y have 0."""
    c = [[0, 0, 0], [100, 10, 0], [70, 90, 0], [190, 160, 0]]
    patch = {"ou": 2, "ov": 2, "nu": 2, "nv": 2, "ku": [0, 0, 1, 1], "kv": [0, 0, 1, 1], "poles": c, "w": None}
    lines = [[c[0], c[1]], [c[1], c[3]], [c[3], c[2]], [c[2], c[0]]]
    s = Sheet({"kind": "other", "nurbs": patch, "pt": [90, 65, 0], "n": [0, 0, 1]}, lines)
    q, h = s.uv([[60, 40, 0], [90, 65, 0], [120, 95, 0]]), 0.05
    for g, want in ((lambda p: p[:, 0] ** 2, 2), (lambda p: p[:, 0] * p[:, 1], 0), (lambda p: p[:, 0], 0), (lambda p: p[:, 1], 0)):
        f = lambda i, j: g(s.at(q + [i * h, j * h])[0])                                                                # noqa: E731, B023
        uu, vv = (f(1, 0) - 2 * f(0, 0) + f(-1, 0)) / h ** 2, (f(0, 1) - 2 * f(0, 0) + f(0, -1)) / h ** 2
        uv = (f(1, 1) - f(1, -1) - f(-1, 1) + f(-1, -1)) / (4 * h * h)
        u, v = (f(1, 0) - f(-1, 0)) / (2 * h), (f(0, 1) - f(0, -1)) / (2 * h)
        assert sum(k * d for k, d in zip(s.terms(q), (uu, uv, vv, u, v))) == pytest.approx(np.full(3, float(want)), abs=1e-4)


# ---- refusals ---------------------------------------------------------------------------------------
def test_faces_that_take_no_crown_are_refused():
    line = [[[0, 0, 0], [1, 0, 0]]]
    with pytest.raises(ValueError, match="the face is a cone: only flat, cylindrical and free-form"):
        Sheet({"kind": "cone", "pt": [0, 0, 0], "n": [0, 0, 1]}, line)
    with pytest.raises(ValueError, match="no numbers for this free-form face"):
        Sheet({"kind": "other", "pt": [0, 0, 0], "n": [0, 0, 1]}, line)
    with pytest.raises(ValueError, match="closes in a ring across it"):
        ring_face(0.2, 1.2, turned=True)
    for s, lines in (ring_face(0, 2 * math.pi), wall(0, 2 * math.pi)[:2]):
        with pytest.raises(ValueError, match="runs all the way round"):
            s.outline(lines)


# ---- walls over several sides ---------------------------------------------------------------------------
def test_a_run_measures_along_its_sides():
    from solid_edge_mcp.se import padding
    sides = padding.sides_of([[0, 0], [300, 0, math.tan(math.pi / 8)], [400, 100], [400, 300]])[:3]
    s = Sheet({"kind": "run", "n": [0, -1, 0], "pt": [150, 0, 0], "sides": sides, "turn": 1, "ring": False}, [[[0, 0, 0], [300, 0, 0]]])
    arc = 100 * math.pi / 2
    for u, p, n in ((-20, (-20, 0), (0, -1)), (150, (150, 0), (0, -1)), (300 + arc / 2, (300 + 100 / math.sqrt(2), 100 - 100 / math.sqrt(2)), (0.5 ** 0.5, -0.5 ** 0.5)),
                    (300 + arc + 50, (400, 150), (1, 0)), (300 + arc + 230, (400, 330), (1, 0))):
        q, a, b = s.at([[u, 7.0]])
        assert q[0] == pytest.approx([*p, 7]) and s.out([[u, 7.0]])[0] == pytest.approx([*n, 0], abs=1e-9)
        assert np.cross(a[0], b[0]) == pytest.approx([*n, 0], abs=1e-9)
        inwards = np.array([*p, 7]) - 12 * np.array([*n, 0])
        assert s.uv([inwards])[0] == pytest.approx([u, 7])
    assert [j[0] for j in s.joints] == pytest.approx([300, 300 + arc]) and [j[1] for j in s.joints] == pytest.approx([0.01, 0.01])
