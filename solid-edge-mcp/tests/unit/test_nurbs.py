"""B-spline surfaces as plain numbers (no Solid Edge). The test surfaces are exact by construction: polynomials written
as B-splines over any knots, and circles as rational B-splines, so every answer has a formula to compare with."""
import math
import time

import pytest

from solid_edge_mcp.se import nurbs as N


# ---- exact test surfaces ----------------------------------------------------------
def knots(lo, hi, order, spans):
    return [lo] * order + [lo + (hi - lo) * i / spans for i in range(1, spans)] + [hi] * order


def _polar(t, order):
    """Per pole: what 1, x, x^2 ... of the parameter contribute to it (the exact B-spline form of a power)."""
    out = []
    for j in range(len(t) - order):
        e = [1.0] + [0.0] * (order - 1)
        for x in t[j + 1:j + order]:
            for k in range(order - 1, 0, -1):
                e[k] += e[k - 1] * x
        out.append([v / math.comb(order - 1, k) for k, v in enumerate(e)])
    return out


def poly_surface(xs, ys, z, ku, kv, ou=4, ov=4):
    """x = sum xs[k] u^k, y = sum ys[k] v^k, z = sum z[k][l] u^k v^l as a B-spline over the knots ku, kv."""
    pu, pv = _polar(ku, ou), _polar(kv, ov)
    poles = [[sum(c * a for c, a in zip(xs, eu)), sum(c * b for c, b in zip(ys, ev)),
              sum(z[k][m] * eu[k] * ev[m] for k in range(len(z)) for m in range(len(z[k])))]
             for ev in pv for eu in pu]
    return {"ou": ou, "ov": ov, "nu": len(pu), "nv": len(pv), "ku": list(ku), "kv": list(kv), "poles": poles, "w": None}


def crown_height(h, x, y, w=565.0, d=540.0, base=100.0):
    return base + h * (1 - (2 * x / w) ** 2) * (1 - (2 * y / d) ** 2)


def crown(h=32.0, w=565.0, d=540.0, base=100.0, spans=8, order=4, x0=None, x1=None):
    """A cushion top: 0 at the outline, h higher in the middle. x0, x1 = only that strip of it."""
    a, b = 4 / w ** 2, 4 / d ** 2
    z = [[base + h, 0, -h * b], [0, 0, 0], [-h * a, 0, h * a * b]]
    return poly_surface([0, 1], [0, 1], z, knots(-w / 2 if x0 is None else x0, w / 2 if x1 is None else x1, order, spans),
                        knots(-d / 2, d / 2, order, spans), order, order)


def quarter_cylinder(r, height, a0=0.0):
    """Exact quarter circle about the z axis from angle a0, swept straight up: rational, order 3 x 2."""
    def at(a, k=1.0):
        return [r * k * math.cos(a0 + a), r * k * math.sin(a0 + a)]
    arc = [at(0), at(math.pi / 4, math.sqrt(2)), at(math.pi / 2)]
    return {"ou": 3, "ov": 2, "nu": 3, "nv": 2, "ku": [0.0] * 3 + [1.0] * 3, "kv": [0.0] * 2 + [1.0] * 2,
            "poles": [[*p, z] for z in (0.0, height) for p in arc], "w": [1.0, math.sqrt(0.5), 1.0] * 2}


# ---- points and derivatives ---------------------------------------------------------
CUBIC = [[3.0, -0.2, 0.004, 1e-5], [0.1, 0.02, -3e-4, 0], [-0.003, 1e-4, 0, 0], [2e-5, 0, 0, -1e-9]]


def cubic(x, y, dx=0, dy=0):
    """CUBIC or one of its derivatives at x, y."""
    def power(v, k, d):
        return 0.0 if k < d else math.perm(k, d) * v ** (k - d)
    return sum(CUBIC[k][m] * power(x, k, dx) * power(y, m, dy) for k in range(4) for m in range(4))


def cubic_surface():
    """Uneven knots, one of them double."""
    return poly_surface([0, 1], [0, 1], CUBIC, [-40.0] * 4 + [-10.0, 5.0, 5.0, 22.0] + [60.0] * 4,
                        [-30.0] * 4 + [1.0, 20.0] + [50.0] * 4)


SPOTS = [(-40, -30), (60, 50), (-40, 50), (5, 1), (22, 20), (-33.3, 17.1), (13.7, -29.9), (59.9, 0.3)]


@pytest.mark.parametrize("x, y", SPOTS)
def test_point_and_derivatives_of_a_known_polynomial(x, y):
    s = cubic_surface()
    p, pu, pv, puu, puv, pvv = N.derivatives(s, x, y)
    assert p == pytest.approx([x, y, cubic(x, y)], abs=1e-10)
    assert N.point(s, x, y) == pytest.approx(p, abs=1e-12)
    assert pu == pytest.approx([1, 0, cubic(x, y, 1, 0)], abs=1e-10)
    assert pv == pytest.approx([0, 1, cubic(x, y, 0, 1)], abs=1e-10)
    assert puu == pytest.approx([0, 0, cubic(x, y, 2, 0)], abs=1e-10)
    assert puv == pytest.approx([0, 0, cubic(x, y, 1, 1)], abs=1e-10)
    assert pvv == pytest.approx([0, 0, cubic(x, y, 0, 2)], abs=1e-10)
    assert N.domain(s) == (-40, 60, -30, 50)


def test_point_outside_the_domain_follows_the_end_piece():
    assert N.point(cubic_surface(), 75.0, -41.0) == pytest.approx([75, -41, cubic(75, -41)], abs=1e-9)


def test_rational_quarter_cylinder_is_a_true_circle():
    s = quarter_cylinder(22.0, 80.0)
    h = 1e-4
    for u in (0.0, 0.13, 0.5, 0.77, 1.0):
        p, pu, pv, puu, puv, pvv = N.derivatives(s, u, 0.4)
        assert math.hypot(p[0], p[1]) == pytest.approx(22, abs=1e-12) and p[2] == pytest.approx(32)
        assert N.normal(s, u, 0.4) == pytest.approx([p[0] / 22, p[1] / 22, 0], abs=1e-12)
        assert pv == pytest.approx([0, 0, 80], abs=1e-12) and pvv == pytest.approx([0, 0, 0], abs=1e-12)
        assert puv == pytest.approx([0, 0, 0], abs=1e-12)
        a, b = N.point(s, u - h, 0.4), N.point(s, u + h, 0.4)
        assert pu == pytest.approx([(j - i) / (2 * h) for i, j in zip(a, b)], abs=1e-4)
        assert puu == pytest.approx([(i + j - 2 * c) / h ** 2 for i, j, c in zip(a, b, p)], abs=1e-3)


def test_degree_one_surface_has_no_second_derivative():
    s = poly_surface([0, 1], [0, 1], [[1, 2], [3, 0.5]], knots(0, 10, 2, 2), knots(0, 4, 2, 1), 2, 2)
    p, pu, pv, puu, puv, pvv = N.derivatives(s, 7, 3)
    assert p[2] == pytest.approx(1 + 6 + 21 + 0.5 * 21)
    assert pu[2] == pytest.approx(3 + 1.5) and pv[2] == pytest.approx(2 + 3.5) and puv[2] == pytest.approx(0.5)
    assert puu == [0, 0, 0] and pvv == [0, 0, 0]


# ---- nearest point --------------------------------------------------------------------
def octant(r):
    """An eighth of a sphere: its upper side has shrunk to the pole."""
    k = math.sqrt(0.5)
    arc = [(1, 0, 1), (1, 1, k), (0, 1, 1)]
    return {"ou": 3, "ov": 3, "nu": 3, "nv": 3, "ku": [0.0] * 3 + [1.0] * 3, "kv": [0.0] * 3 + [1.0] * 3,
            "poles": [[r * x * c, r * y * c, r * z] for c, z, _ in arc for x, y, _ in arc],
            "w": [a * b for _, _, b in arc for _, _, a in arc]}


def full_cylinder(r, height):
    """The whole circle in one surface: it closes at angle 0."""
    q = [quarter_cylinder(r, height, k * math.pi / 2) for k in range(4)]
    rows = [[p for k, s in enumerate(q) for p in s["poles"][3 * j + (k > 0):3 * j + 3]] for j in (0, 1)]
    return {**q[0], "nu": 9, "ku": [0.0] * 3 + [1.0, 1.0, 2.0, 2.0, 3.0, 3.0] + [4.0] * 3, "poles": rows[0] + rows[1],
            "w": [1.0 if i % 2 == 0 else math.sqrt(0.5) for i in range(9)] * 2}


def wavy(w=600.0, d=400.0, high=15.0, long=150.0):
    """Waves both ways, the heights are those of its poles."""
    ku, kv = knots(0, w, 4, 16), knots(0, d, 4, 12)
    xs, ys = [e[1] for e in _polar(ku, 4)], [e[1] for e in _polar(kv, 4)]
    k = 2 * math.pi / long
    poles = [[x, y, high * math.sin(k * x) * math.cos(k * y)] for y in ys for x in xs]
    return {"ou": 4, "ov": 4, "nu": len(xs), "nv": len(ys), "ku": ku, "kv": kv, "poles": poles, "w": None}


def test_closest_is_the_foot_of_the_normal():
    s = N.prepare(crown())
    for x in (-282.5, -270.0, -101.3, 0.0, 33.3, 250.1, 282.5):
        for y in (-270.0, -1.7, 88.8, 269.0):
            p, n = N.point(s, x, y), N.normal(s, x, y)
            for d in (5.0, 0.3, 0.0, -0.01, -5.0):
                u, v, q, dist = N.closest(s, [a + d * b for a, b in zip(p, n)])
                assert dist == pytest.approx(abs(d), abs=1e-6), (x, y, d)
                assert q == pytest.approx(p, abs=1e-6) and (u, v) == pytest.approx((x, y), abs=1e-6)


def test_closest_beyond_the_edge_stays_on_the_edge():
    s = crown()
    u, v, q, dist = N.closest(s, [282.5 + 50, 40.0, 103.0])
    assert (u, v) == pytest.approx((282.5, 40)) and q == pytest.approx([282.5, 40, 100])
    assert dist == pytest.approx(math.hypot(50, 3))
    assert N.closest(s, [-300, -300, 90])[2] == pytest.approx([-282.5, -270, 100])


def test_closest_finds_the_right_wave():
    s = N.prepare(wavy())
    dense = [N.point(s, 600 * i / 120, 400 * j / 80) for i in range(121) for j in range(81)]
    for k in range(40):
        p = [(k * 0.618034 % 1) * 640 - 20, (k * 0.754878 % 1) * 440 - 20, (k * 0.569840 % 1) * 160 - 80]
        u, v, q, dist = N.closest(s, p)
        assert dist <= min(math.dist(p, x) for x in dense) + 1e-9, p
        assert N.point(s, u, v) == pytest.approx(q, abs=1e-9) and math.dist(p, q) == pytest.approx(dist)


def test_closest_across_the_seam_of_a_closed_surface():
    s = N.prepare(full_cylinder(25.0, 60.0))
    for deg in (-20, -3, -0.01, 0, 0.01, 4, 90, 181.5):
        a = math.radians(deg)
        q, dist = N.closest(s, [27 * math.cos(a), 27 * math.sin(a), 30])[2:]
        assert dist == pytest.approx(2, abs=1e-6), deg
        assert q == pytest.approx([25 * math.cos(a), 25 * math.sin(a), 30], abs=1e-6)


def test_closest_on_a_crease():
    """A ridge: the nearest point is where no side of the roof stands square to the way there."""
    roof = {"ou": 2, "ov": 2, "nu": 3, "nv": 2, "ku": [-50.0, -50.0, 0.0, 50.0, 50.0], "kv": [0.0, 0.0, 80.0, 80.0],
            "poles": [[x, y, -abs(x) / 2] for y in (0.0, 80.0) for x in (-50.0, 0.0, 50.0)], "w": None}
    u, v, q, dist = N.closest(roof, [3.0, 41.0, 10.0])
    assert dist == pytest.approx(math.hypot(3, 10), abs=1e-6) and q == pytest.approx([0, 41, 0], abs=1e-4)


def test_closest_and_normal_where_a_side_is_a_point():
    s = N.prepare(octant(40.0))
    for p in ([0, 0, 43], [0.01, 0.02, 43], [3, 1, 38], [0, 0, 40]):
        size = math.hypot(*p)
        q, dist = N.closest(s, p)[2:]
        assert dist == pytest.approx(abs(size - 40), abs=1e-6)
        assert q == pytest.approx([40 * x / size for x in p], abs=1e-6)
    n = N.normal(s, 0.3, 1.0)
    assert abs(n[2]) == pytest.approx(1, abs=1e-6) and math.hypot(*n) == pytest.approx(1)


def test_closest_with_a_good_or_a_bad_guess():
    s = N.prepare(wavy())
    p = [a + 2 * b for a, b in zip(N.point(s, 222, 111), N.normal(s, 222, 111))]
    for guess in (None, (221, 112), (600, 0), (222 + 150, 111)):
        u, v, q, dist = N.closest(s, p, guess)
        assert dist == pytest.approx(2, abs=1e-6) and (u, v) == pytest.approx((222, 111), abs=1e-5), guess


def test_prepare_leaves_the_surface_alone():
    s = crown()
    before = repr(s)
    ready = N.prepare(s)
    assert repr(s) == before and N.closest(ready, [10, 20, 140]) == N.closest(s, [10, 20, 140])
    assert N.prepare(ready) is ready


# ---- continuation past the edge, moving --------------------------------------------------
def ends(s, t, k=101):
    """Parameters along the sides: (side, u, v) with u or v at the end of s, and the same place on the wider t."""
    a0, a1, b0, b1 = N.domain(s)
    c0, c1, d0, d1 = N.domain(t)
    for i in range(k):
        u, v = a0 + (a1 - a0) * i / (k - 1), b0 + (b1 - b0) * i / (k - 1)
        yield 0, (a0, v), (c0, v)
        yield 1, (a1, v), (c1, v)
        yield 2, (u, b0), (u, d0)
        yield 3, (u, b1), (u, d1)


@pytest.mark.parametrize("make, height", [(crown, lambda x, y: crown_height(32, x, y)), (cubic_surface, cubic)])
def test_extend_runs_on_exactly_on_all_four_sides(make, height):
    s = make()
    before = repr(s)
    t = N.extend(s, 25.0)
    assert repr(s) == before and [t[k] for k in ("ou", "ov", "nu", "nv")] == [s[k] for k in ("ou", "ov", "nu", "nv")]
    a0, a1, b0, b1 = N.domain(s)
    c0, c1, d0, d1 = N.domain(t)
    for i in range(12):
        for j in range(12):
            u, v = a0 + (a1 - a0) * i / 11, b0 + (b1 - b0) * j / 11
            assert N.point(t, u, v) == pytest.approx(N.point(s, u, v), abs=1e-9)
            u, v = c0 + (c1 - c0) * i / 11, d0 + (d1 - d0) * j / 11
            assert N.point(t, u, v) == pytest.approx([u, v, height(u, v)], abs=1e-8)
    moved = [[], [], [], []]
    for side, old, new in ends(s, t):
        moved[side].append(math.dist(N.point(s, *old), N.point(t, *new)))
    assert all(25 - 1e-6 <= min(m) < 25.6 for m in moved)      # every point at least that far, not much more


def test_extend_single_sides():
    s = crown()
    t = N.extend(s, (0, 10, 0, 0))
    assert N.domain(t)[0] == -282.5 and N.domain(t)[1] > 292 and N.domain(t)[2:] == (-270, 270)
    assert N.extend(s, 0) == s


def test_extend_a_rational_surface_stays_a_circle():
    s = quarter_cylinder(22.0, 80.0)
    t = N.extend(N.prepare(s), 10.0)
    assert "grid" not in t and min(t["w"]) > 0
    c0, c1, d0, d1 = N.domain(t)
    for i in range(21):
        p = N.point(t, c0 + (c1 - c0) * i / 20, d0)
        assert math.hypot(p[0], p[1]) == pytest.approx(22, abs=1e-9) and p[2] == pytest.approx(-10)
        assert N.point(t, i / 20, 0.3) == pytest.approx(N.point(s, i / 20, 0.3), abs=1e-9)
    for side, old, new in ends(s, t):
        assert math.dist(N.point(s, *old), N.point(t, *new)) >= 10 - 1e-6


@pytest.mark.parametrize("by", [43.0, 100.0, -1.0])
def test_extend_refuses_what_the_surface_cannot_do(by):
    """43 mm: the circle would pass a half turn (a weight reaches 0); 100 mm: it never gets that far away."""
    with pytest.raises(ValueError):
        N.extend(quarter_cylinder(22.0, 80.0), (0, by, 0, 0))


def test_transform_turns_mirrors_and_moves():
    rows, shift = [[0, -1, 0], [0.6, 0, 0.8], [0.8, 0, -0.6]], [5, -7, 11]
    for s in (N.prepare(crown()), quarter_cylinder(22.0, 80.0)):
        t = N.transform(s, rows, shift)
        for u, v in ((0, 0), (0.7, 0.2), (1, 1)):
            p = N.point(s, u, v)
            want = [sum(a * b for a, b in zip(r, p)) + d for r, d in zip(rows, shift)]
            assert N.point(t, u, v) == pytest.approx(want, abs=1e-9)
            assert N.closest(t, want)[3] == pytest.approx(0, abs=1e-6)
    assert N.point(N.transform(crown(), None, shift), 0, 0) == pytest.approx([5, -7, 143])


def test_fifty_searches_are_quick():
    s = N.prepare(crown())
    t = time.perf_counter()
    for i in range(50):
        N.closest(s, [i * 5.0, 100 - i * 3.0, 135])
    assert time.perf_counter() - t < 0.5


# ---- closed surfaces (knots running past the seam) ---------------------------------
def tapered_tube(r0=20.0, r1=12.0, height=400.0, n=8):
    """The side of a tapered round leg the way CAD files write it: a periodic cubic around, a straight line up; n
    different poles, the first three repeated at the end, evenly spaced knots running past the seam at both ends."""
    ring = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n)]
    around = ring + ring[:3]
    return {"ou": 4, "ov": 2, "nu": n + 3, "nv": 2, "ku": [float(k) for k in range(-3, n + 4)], "kv": [0.0, 0.0, 1.0, 1.0],
            "poles": [[r * x, r * y, z] for r, z in ((r0, 0.0), (r1, height)) for x, y in around], "w": None}


def test_clamp_keeps_the_surface_and_closes_the_seam():
    s = tapered_tube()
    c = N.clamp(s)
    n = 8
    assert c["ku"][:4] == [0.0] * 4 and c["ku"][-4:] == [float(n)] * 4 and N.domain(c) == (0.0, float(n), 0.0, 1.0)
    p = s["poles"]
    for i in range(n + 1):                                   # a cubic at its knots: (P0 + 4 P1 + P2) / 6
        want = [(p[i][k] + 4 * p[i + 1][k] + p[i + 2][k]) / 6 for k in range(3)]
        assert math.dist(N.point(c, i, 0.0), want) < 1e-9
    assert N.closed(c) == (True, False) and N.closed(crown()) == (False, False)
    assert N.clamp(c) is c


def test_clamp_with_weights():
    s = dict(tapered_tube(), w=[1.0 + 0.1 * (i % 8 == 2) for i in range(22)])
    s["w"][8:11], s["w"][19:22] = s["w"][0:3], s["w"][11:14]
    c = N.clamp(s)
    w, p = s["w"], s["poles"]
    for i in range(9):
        b = [1 / 6, 4 / 6, 1 / 6]
        den = sum(q * w[i + j] for j, q in enumerate(b))
        want = [sum(q * w[i + j] * p[i + j][k] for j, q in enumerate(b)) / den for k in range(3)]
        assert math.dist(N.point(c, i, 0.0), want) < 1e-9


def test_a_closed_surface_grows_along_its_open_direction_only():
    c = N.clamp(tapered_tube())
    e = N.extend(c, (0.0, 0.0, 25.0, 25.0))
    u0, u1, v0, v1 = N.domain(e)
    assert N.point(e, u0, v0)[2] < -20 and N.point(e, u0, v1)[2] > 420
    assert N.closed(e) == (True, False) and math.dist(N.point(e, u0, v0), N.point(e, u1, v0)) < 1e-9


def test_distances_of_many_points_equal_the_exact_one():
    import random
    rnd = random.Random(3)
    s = poly_surface([0, 1], [0, 1], [[5, 0.1, -0.002], [0.05, 0, 0], [-0.001, 0, 0]], knots(-100, 100, 4, 9), knots(-60, 60, 4, 5), 4, 4)
    tube = quarter_cylinder(10.0, 20.0)
    for srf, box in ((s, ((-130, 130), (-80, 80), (-40, 60))), (tube, ((-5, 20), (-5, 20), (-5, 25)))):
        pts = [[rnd.uniform(*b) for b in box] for _ in range(200)] + [N.point(srf, *(
            a + (b - a) * rnd.random() for a, b in (N.domain(srf)[:2], N.domain(srf)[2:]))) for _ in range(60)]
        want = [N.closest(srf, p)[3] for p in pts]
        got = N.distances(srf, pts, 1e9)                        # the array part alone
        assert max(got[200:]) < 1e-9
        assert sum(abs(a - b) < 1e-6 for a, b in zip(got, want)) > 245 and all(a > b - 1e-6 for a, b in zip(got, want))
        top = N.distances(srf, pts, 0.01)                       # with closest() for the worst five
        assert sorted(top)[-1] == pytest.approx(max(want), abs=1e-6) or max(top) >= max(want) - 1e-6
    assert N.distances(s, []) == []
