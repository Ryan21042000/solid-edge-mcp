"""Skins through cross-sections (no Solid Edge), against bodies with a known volume: cylinder, cone, pyramid, twisted bar, ring.
The surfaces are looked at with the textbook recursion below and a triangle mesh made here, never with skin's own numbers."""
import math

import numpy as np
import pytest

from solid_edge_mcp.se import nurbs as N
from solid_edge_mcp.se import skin as S


# ---- sections ----------------------------------------------------------------------
def ring(a, z=0.0, n=24, b=None, start=0.0):
    """n points of a circle at the height z; b: of an ellipse with the half axes a, b. start: angle of the first point (degrees)."""
    b = a if b is None else b
    return [[a * math.cos(t), b * math.sin(t), z] for t in (math.radians(start) + 2 * math.pi * k / n for k in range(n))]


def square(w, z=0.0, turn=0.0):
    """The corners of a square, turned about its middle (degrees)."""
    return ring(w / math.sqrt(2), z, 4, start=turn + 45)


def around(section, r, n):
    """A section [[x, z], ...] standing at n places around the z axis, r away from it."""
    return [[[(r + x) * math.cos(t), (r + x) * math.sin(t), z] for x, z in section] for t in (2 * math.pi * k / n for k in range(n))]


def moved(sections, turn=(20.0, 35.0, -50.0), by=(300.0, -80.0, 1200.0)):
    """Everything turned about x, y, z and shifted."""
    m = np.eye(3)
    for i, a in enumerate(map(math.radians, turn)):
        j, k = (i + 1) % 3, (i + 2) % 3
        r = np.eye(3)
        r[j, j], r[j, k], r[k, j], r[k, k] = math.cos(a), -math.sin(a), math.sin(a), math.cos(a)
        m = r @ m
    return np.asarray(sections, float) @ m.T + by


# ---- a look at the surfaces --------------------------------------------------------
def textbook(k, order, t):
    """(len(t), poles): the B-splines as every textbook defines them (Cox - de Boor)."""
    k, t = np.asarray(k, float), np.asarray(t, float)[:, None]
    b = ((k[:-1] <= t) & (t < k[1:])).astype(float)
    b[t[:, 0] == k[-1], np.flatnonzero(k[:-1] < k[1:])[-1]] = 1.0            # the last value belongs to the last piece
    for d in range(1, order):
        up, down = k[d:-1] - k[:-d - 1], k[d + 1:] - k[1:-d]
        b = np.where(up > 0, (t - k[:-d - 1]) / np.where(up > 0, up, 1), 0) * b[:, :-1] + \
            np.where(down > 0, (k[d + 1:] - t) / np.where(down > 0, down, 1), 0) * b[:, 1:]
    return b


def look(s, u, v):
    """(len(v), len(u), 3): points of a surface."""
    p = np.reshape(s["poles"], (s["nv"], s["nu"], 3))
    return np.einsum("vj,jik,ui->vuk", textbook(s["kv"], s["ov"], v), p, textbook(s["ku"], s["ou"], u))


def fan(line):
    """Triangles between a closed line and its middle."""
    mid = np.broadcast_to(line.mean(0), line[1:].shape)
    return np.stack([mid, line[:-1], line[1:]], 1)


def facets(s, n):
    """A surface as triangles, their normals along du x dv."""
    t = np.linspace(0, 1, n + 1)
    p = look(s, t, t)
    a, b, c, d = p[:-1, :-1], p[:-1, 1:], p[1:, 1:], p[1:, :-1]
    return np.concatenate([np.stack(x, 2).reshape(-1, 3, 3) for x in ((a, b, c), (a, c, d))])


def mesh_volume(b, n=60):
    """The volume inside a triangle mesh of the body. Twice as fine leaves a quarter of the error, so that goes out too."""
    def once(n):
        mesh = [facets(s, n) for s in b["sides"]]
        for cap, end, turned in zip(b["caps"], (0.0, 1.0), (True, False)):
            line = np.concatenate([look(s, np.linspace(0, 1, n + 1), [end])[0][:-1] for s in b["sides"]])
            t = fan(np.concatenate([line, line[:1]])) if cap is None else facets(cap, n)
            mesh.append(t[:, ::-1] if turned else t)
        x = np.concatenate(mesh)
        return float(np.einsum("ij,ij->", x[:, 0], np.cross(x[:, 1], x[:, 2])) / 6)
    return abs(4 * once(2 * n) - once(n)) / 3


# ---- parameters and B-splines --------------------------------------------------------
def test_parameters_follow_the_lengths_between_the_points():
    assert S.params(np.array([[0, 0, 0], [30, 0, 0], [30, 40, 0], [30, 40, 130.0]])) == pytest.approx([0, 30 / 200, 70 / 200, 1])


def test_parameters_are_the_mean_over_all_lines_and_a_point_that_stays_in_place_does_not_count():
    line = np.array([[0, 0, 0], [10, 0, 0], [40, 0, 0.0]])
    grid = np.stack([line, 7 * line[:, [1, 0, 2]], np.zeros((3, 3))], 1)
    assert S.params(grid) == pytest.approx([0, 0.25, 1])
    other = np.array([[0, 5, 0], [30, 5, 0], [40, 5, 0.0]])
    assert S.params(np.stack([line, other], 1)) == pytest.approx([0, 0.5, 1])


@pytest.mark.parametrize("order", [2, 3, 4])
def test_every_basis_function_is_the_textbook_one(order):
    k = np.array([0.0] * order + [0.07, 0.2, 0.55, 0.6, 0.93] + [1.0] * order)
    t = np.array([0.0, 0.03, 0.1, 0.2, 0.31, 0.57, 0.8, 0.95, 1.0])
    assert S.basis(k, order, t) == pytest.approx(textbook(k, order, t), abs=1e-12)
    t, h = t[[1, 2, 4, 5, 6, 7]], 1e-5
    a, b, c = (textbook(k, order, t + d) for d in (-h, 0, h))
    assert S.basis(k, order, t, 1) == pytest.approx((c - a) / (2 * h), abs=1e-6)
    assert S.basis(k, order, t, 2) == pytest.approx((a - 2 * b + c) / h ** 2, abs=1e-3)


@pytest.mark.parametrize("order", [2, 3, 4])
def test_poles_at_the_greville_places_make_the_straight_line(order):
    k = np.array([0.0] * order + [0.1, 0.15, 0.8] + [1.0] * order)
    t = np.linspace(0, 1, 21)
    assert textbook(k, order, t) @ S.greville(k, order) == pytest.approx(t, abs=1e-12)


# ---- a surface through a grid ----------------------------------------------------------
@pytest.mark.parametrize("loop_u, loop_v", [(False, False), (True, False), (False, True), (True, True)])
def test_a_surface_runs_through_every_point_of_its_grid(loop_u, loop_v):
    grid = np.array(around([[20 * math.cos(a), 12 * math.sin(a) + 3 * math.cos(2 * a)] for a in (0.0, 0.5, 1.4, 2.0, 3.5, 4.1, 5.2)], 90, 9))
    tu = S.params(np.concatenate([grid, grid[:, :1]], 1).transpose(1, 0, 2))[:-1] if loop_u else S.params(grid.transpose(1, 0, 2))
    tv = S.params(np.concatenate([grid, grid[:1]]))[:-1] if loop_v else S.params(grid)
    s = S.through(grid, tu, tv, loop_u, loop_v)
    assert look(s, tu, tv) == pytest.approx(grid, abs=1e-9)
    assert N.closed(s) == (loop_u, loop_v)


def test_a_bicubic_shape_comes_back_exactly_from_uneven_points():
    f = lambda u, v: np.stack([400 * u, 300 * v, 50 * (u ** 3 - 2 * u * u) * (1 + v - 3 * v ** 3)], -1)              # noqa: E731
    tu, tv = np.array([0, 0.05, 0.3, 0.35, 0.8, 1.0]), np.array([0, 0.4, 0.45, 0.9, 1.0])
    s = S.through(f(*np.meshgrid(tu, tv)), tu, tv)
    u, v = np.linspace(0, 1, 17), np.linspace(0, 1, 13)
    assert look(s, u, v) == pytest.approx(f(*np.meshgrid(u, v)), abs=1e-9)


def test_a_closed_surface_has_no_kink_at_its_seam():
    """Point, slope and curvature are the same at both ends of the parameters."""
    s = S.body([ring(60, 0, 11, 35), ring(45, 200, 11, 50)], [])["sides"][0]
    u0, u1, v0, v1 = N.domain(s)
    for v in (v0, 0.3, v1):
        a, b = N.derivatives(s, u0, v), N.derivatives(s, u1, v)
        for x, y in zip(a, b):
            assert x == pytest.approx(y, abs=1e-7)


def test_two_sections_are_joined_by_straight_lines_and_three_by_parabolas():
    a, b, c = ring(50), ring(30, 200), ring(50, 400)
    two, three = S.body([a, b], [])["sides"][0], S.body([a, b, c], [])["sides"][0]
    t = np.linspace(0, 1, 9)
    p = look(two, t, [0, 0.25, 1])
    assert p[1] == pytest.approx(0.75 * p[0] + 0.25 * p[2], abs=1e-9)
    p = look(three, t, [0, 0.25, 0.5, 0.75, 1])
    assert (p[0] - 4 * p[1] + 6 * p[2] - 4 * p[3] + p[4]) == pytest.approx(np.zeros((9, 3)), abs=1e-9)
    assert (p[0] - 3 * p[1] + 3 * p[2] - p[3]) == pytest.approx(np.zeros((9, 3)), abs=1e-9)


# ---- volumes ---------------------------------------------------------------------------------
@pytest.mark.parametrize("r0, r1, h", [(40.0, 40.0, 500.0), (40.0, 25.0, 700.0), (2.0, 1.0, 2000.0), (300.0, 0.5, 90.0)])
def test_a_round_bar_or_cone(r0, r1, h):
    want = math.pi * h / 3 * (r0 * r0 + r0 * r1 + r1 * r1)
    assert S.volume(S.body([ring(r0), ring(r1, h)], [])) == pytest.approx(want, rel=2e-5)


@pytest.mark.parametrize("w0, w1, h", [(40.0, 40.0, 500.0), (60.0, 25.0, 700.0), (0.5, 0.5, 2000.0), (2000.0, 0.5, 0.5)])
def test_a_square_bar_or_pyramid_is_exact(w0, w1, h):
    b = S.body([square(w0), square(w1, h)], [0, 1, 2, 3])
    assert S.volume(b) == pytest.approx(h / 3 * (w0 * w0 + w0 * w1 + w1 * w1), rel=1e-9)
    assert len(b["sides"]) == 4 and b["caps"] == [None, None]


@pytest.mark.parametrize("turn", [0, 30, 45, 90, 135])
def test_a_square_bar_twisted_from_end_to_end(turn):
    """Every section is the square again, smaller by |1 - t + t e^(i turn)|: the volume is w w h (1 - (1 - cos turn) / 3)."""
    b = S.body([square(50), square(50, 100, turn)], [0, 1, 2, 3])
    assert S.volume(b) == pytest.approx(250000 * (1 - (1 - math.cos(math.radians(turn))) / 3), rel=1e-9)


@pytest.mark.parametrize("corners, section, area", [
    ([], [[20 * math.cos(2 * math.pi * k / 24), 20 * math.sin(2 * math.pi * k / 24)] for k in range(24)], math.pi * 400),
    ([0, 1, 2, 3], [[-20, -10], [20, -10], [20, 10], [-20, 10]], 800.0)])
def test_a_closed_ring_has_the_volume_of_pappus(corners, section, area):
    b = S.body(around(section, 100, 24), corners, loop=True)
    assert S.volume(b) == pytest.approx(2 * math.pi * 100 * area, rel=5e-5)
    assert b["caps"] == []


@pytest.mark.parametrize("up", [1.0, 40.0, -90.0])
def test_a_block_with_one_corner_of_its_top_pulled_up(up):
    """The top is the straight-lined face between its four edges: a quarter of `up` more all over."""
    top = [[0, 0, 200], [300, 0, 200], [300, 150, 200 + up], [0, 150, 200]]
    b = S.body([[[x, y, 0] for x, y, _ in top], top], [0, 1, 2, 3])
    assert S.volume(b) == pytest.approx(300 * 150 * (200 + up / 4), rel=1e-9)
    assert b["caps"][0] is None and b["caps"][1] is not None


def shell(z, n=20):
    """A section that changes its shape on the way up: round, then three-sided, leaning over."""
    t = [2 * math.pi * k / n for k in range(n)]
    r = [80 + 0.05 * z * math.cos(3 * a) + 6 * math.sin(2 * a) for a in t]
    return [[q * math.cos(a) + 0.2 * z, 0.7 * q * math.sin(a), z + 0.1 * q * math.cos(a)] for q, a in zip(r, t)]


def sofa(z, crooked):
    """A section with four corners and bent sides; crooked: it lies in no plane."""
    a = [[-100, -60], [0, -75 - z / 10], [100, -60], [110, 0], [100, 60], [0, 75], [-100, 60], [-95, 0]]
    return [[x * (1 + z / 900), y, z + crooked * x * y / 300] for x, y in a]


def lens(z):
    """A section of two bows that meet in two corners, narrower on the way up."""
    bow = [[x, (40 - z / 20) * (1 - (x / 100) ** 2)] for x in np.linspace(-100, 100, 7)]
    return [[x, -y, z] for x, y in bow[:-1]] + [[x, y, z] for x, y in bow[:0:-1]]


@pytest.mark.parametrize("name, sections, corners, loop", [
    ("smooth all around", [shell(z) for z in (0, 120, 200, 420)], [], False),
    ("four corners", [sofa(z, 0) for z in (0, 90, 300)], [0, 2, 4, 6], False),
    ("two corners", [lens(z) for z in (0, 90, 300)], [0, 6], False),
    ("crooked ends", [sofa(0, 1), sofa(90, 0), sofa(300, -2)], [0, 2, 4, 6], False),
    ("round to square", [ring(60, 0, 24, start=45), [[60 * max(-1, min(1, 1.4 * math.cos(a))), 60 * max(-1, min(1, 1.4 * math.sin(a))), 250]
                                                  for a in (math.radians(45 + 15 * k) for k in range(24))]], [0, 6, 12, 18], False),
    ("ring", around([[30, 0], [12, 14], [-5, 20], [-30, 0], [0, -20]], 150, 13), [], True)])
def test_the_volume_is_that_of_a_fine_mesh_wherever_the_body_lies(name, sections, corners, loop):
    b = S.body(sections, corners, loop)
    want = mesh_volume(b)
    assert S.volume(b) == pytest.approx(want, rel=2e-5) and want > 1e5
    assert S.volume(S.body(moved(sections), corners, loop)) == pytest.approx(S.volume(b), rel=1e-9)
    assert S.folds(b) is None


# ---- the same body, given in other words -------------------------------------------------------
@pytest.mark.parametrize("shift", [1, 7])
def test_a_smooth_section_may_start_at_any_of_its_points(shift):
    sections = [shell(z) for z in (0, 200, 420)]
    a, b = S.body(sections, []), S.body([s[shift:] + s[:shift] for s in sections], [])
    assert S.volume(b) == pytest.approx(S.volume(a), rel=1e-9)
    on = N.prepare(a["sides"][0])
    for p in look(b["sides"][0], np.linspace(0, 1, 9), [0.0, 0.37, 1.0]).reshape(-1, 3):
        assert N.closest(on, p.tolist())[3] < 1e-6


def test_a_section_may_run_the_other_way_round():
    for sections, corners in (([shell(z) for z in (0, 200, 420)], []), ([sofa(z, 0) for z in (0, 90, 300)], [1, 3, 5, 7])):
        there, back = S.body(sections, [7 - c for c in corners]), S.body([s[::-1] for s in sections], corners)
        assert S.volume(back) == pytest.approx(S.volume(there), rel=1e-9)
        assert S.folds(back) is None


def test_the_sections_may_come_from_the_other_end():
    sections = [sofa(0, 1), sofa(90, 0), sofa(300, -2)]
    assert S.volume(S.body(sections[::-1], [0, 2, 4, 6])) == pytest.approx(S.volume(S.body(sections, [0, 2, 4, 6])), rel=1e-9)


def test_mirrored_sections_give_the_mirror_image():
    sections = np.array([sofa(0, 1), sofa(90, 0), sofa(300, -2)])
    a, b = S.body(sections, [0, 2, 4, 6]), S.body(sections * [-1, 1, 1], [0, 2, 4, 6])
    for s, m in zip(a["sides"] + a["caps"][::2], b["sides"] + b["caps"][::2]):
        assert np.array(m["poles"]) == pytest.approx(np.array(s["poles"]) * [-1, 1, 1], abs=1e-9)
    assert S.volume(b) == pytest.approx(S.volume(a), rel=1e-12)


def test_corners_in_any_order():
    sections = [sofa(z, 0) for z in (0, 300)]
    assert S.body(sections, [6, 0, 4, 2])["sides"] == S.body(sections, [0, 2, 4, 6])["sides"]


# ---- sides and end faces close ---------------------------------------------------------------------
@pytest.mark.parametrize("points", [2, 5])
def test_every_side_and_end_face_ends_where_its_neighbour_begins(points):
    """points: on the side across from a bent one (2 = straight, only its ends are given)."""
    def section(z, k):
        low = [[x, -50 - 12 * math.cos(math.pi * x / 200), z + k * x / 9] for x in (-100, -60, 0, 60)]
        high = [[x, 50, z - k * x / 9] for x in np.linspace(100, -100, points)[:-1]]
        return low + [[100, -50, z + k * 100 / 9]] + high + [[-100, 50, z + k * 100 / 9]]
    b = S.body([section(0, 1), section(150, 0), section(400, -1)], [0, 4, 5, 4 + points])
    t = np.linspace(0, 1, 33)
    for i, s in enumerate(b["sides"]):
        assert look(s, [1.0], t) == pytest.approx(look(b["sides"][(i + 1) % 4], [0.0], t), abs=1e-9)
    for cap, end in zip(b["caps"], (0.0, 1.0)):
        rim = look(cap, t, [0.0])[0], look(cap, [1.0], t)[:, 0], look(cap, t[::-1], [1.0])[0], look(cap, [0.0], t[::-1])[:, 0]
        for line, s in zip(rim, b["sides"]):
            assert line == pytest.approx(look(s, t, [end])[0], abs=1e-9)
    assert S.volume(b) == pytest.approx(mesh_volume(b), rel=2e-5)


# ---- folds ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, sections, corners", [
    ("the second one runs the other way round", [square(50), square(50, 100)[::-1]], [0, 1, 2, 3]),
    ("the second one starts at the opposite corner", [square(50), square(50, 100, 180)], [0, 1, 2, 3]),
    ("round, the other way round", [ring(50), ring(50, 100)[::-1]], []),
    ("the third section lies before the second", [square(50), square(50, 100), square(50, 40)], [0, 1, 2, 3])])
def test_sections_that_do_not_belong_together_are_a_fold(name, sections, corners):
    at = S.folds(S.body(sections, corners))
    assert at is not None and all(abs(v) <= 100 for v in at)


@pytest.mark.parametrize("half, height", [(20, 20), (5, 20), (20, 5)])
def test_a_ring_folds_where_its_section_reaches_past_the_middle(half, height):
    section = [[-half, -height], [half, -height], [half, height], [-half, height]]
    assert S.folds(S.body(around(section, half * 1.001, 24), [0, 1, 2, 3], loop=True)) is None
    assert S.folds(S.body(around(section, half * 0.999, 24), [0, 1, 2, 3], loop=True)) is not None


# ---- a surface in two halves --------------------------------------------------------------------------------
@pytest.mark.parametrize("sections", [7, 24])
def test_two_halves_are_the_whole_surface(sections):
    s = S.body(around([[20 * math.cos(a), 15 * math.sin(a)] for a in np.arange(12) * math.pi / 6], 100, sections), [], loop=True)["sides"][0]
    a, b = S.halves(s)
    m = a["kv"][-1]
    assert b["kv"][0] == m and 0.3 < m < 0.7
    u = np.linspace(0, 1, 15)
    for half, v in ((a, np.linspace(0, m, 11)), (b, np.linspace(m, 1, 11))):
        assert look(half, u, v) == pytest.approx(look(s, u, v), abs=1e-9)
        assert N.closed(half) == (True, False)


# ---- skin: any curves -------------------------------------------------------------------------------------------
def test_a_skin_between_two_lines_is_the_straight_lined_face():
    s = S.skin([[[0, 0, 0], [100, 0, 0]], [[0, 80, 10], [100, 80, 50]]])
    assert look(s, [0.5], [0.5])[0, 0] == pytest.approx([50, 40, 15])
    assert (s["ou"], s["ov"], s["nu"], s["nv"]) == (2, 2, 2, 2)


def test_a_skin_meets_every_point_when_the_counts_agree():
    curves = [[[x, y, 0.001 * x * x + 0.1 * y] for x in (0, 30, 100, 220, 250)] for y in (0, 50, 180)]
    s = N.prepare(S.skin(curves))
    assert max(N.closest(s, p)[3] for c in curves for p in c) < 1e-6


def test_a_curve_that_runs_the_other_way_is_turned():
    curves = [[[x, y, 0.001 * x * x] for x in (0, 30, 100, 220, 250)] for y in (0, 50, 180)]
    assert S.skin([curves[0], curves[1][::-1], curves[2]]) == S.skin(curves)


@pytest.mark.parametrize("closing_point", [False, True])
def test_loops_with_other_counts_starts_and_ways_round_still_make_the_cone(closing_point):
    """Three circles: 20, 24 and 15 points, started anywhere, one of them running backwards. Loops are lined up by whole points: what is
    left is half a step of twist at the most, and that makes the skin hollow by r (1 - cos(half of it))."""
    loops = [ring(60, 0, 20), ring(50, 100, 24, start=100)[::-1], ring(30, 300, 15, start=-70)]
    s = S.skin([c + c[:1] * closing_point for c in loops], closed=True)
    p = look(s, np.linspace(0, 1, 50), np.linspace(0, 1, 30)).reshape(-1, 3)
    assert np.hypot(p[:, 0], p[:, 1]) == pytest.approx(60 - p[:, 2] / 10, abs=60 * (1 - math.cos(math.pi / 48)) + 0.01)
    assert p[:, 2].min() == pytest.approx(0, abs=1e-6) and p[:, 2].max() == pytest.approx(300, abs=1e-6)


def test_resampled_points_lie_on_the_curve_in_even_steps():
    uneven = [[80 * math.cos(a), 80 * math.sin(a), 5.0] for a in (0, 0.2, 0.5, 0.9, 1.2, 1.7, 2.3, 2.8, 3.3, 4.0, 4.6, 5.2, 5.8)]
    p = S.resampled(uneven, 30, True)
    assert np.hypot(p[:, 0], p[:, 1]) == pytest.approx(np.full(30, 80.0), abs=0.15)
    assert np.linalg.norm(p - np.roll(p, 1, 0), axis=1) == pytest.approx(np.full(30, 160 * math.sin(math.pi / 30)), rel=2e-3)
    line = S.resampled([[0, 0, 0], [1, 2, 2], [100, 200, 200.0]], 6, False)
    assert line == pytest.approx(np.linspace([0, 0, 0], [100, 200, 200], 6), abs=1e-3)


# ---- flat and normal ------------------------------------------------------------------------------------------------
def test_how_far_an_outline_is_off_its_plane():
    assert S.flat(moved([shell(0)])[0]) < 1e-9
    assert S.flat([[0, 0, 0], [100, 0, 0], [100, 100, 1], [0, 100, 0]]) == pytest.approx(0.25, rel=1e-3)    # a quarter up or down


def test_the_normal_is_right_handed_to_the_way_round():
    assert S.normal(ring(50, 10)) == pytest.approx([0, 0, 1]) and S.normal(ring(50, 10)[::-1]) == pytest.approx([0, 0, -1])
    n = np.cross(*(np.diff(moved([square(50)])[0], axis=0)[:2]))
    assert S.normal(moved([square(50)])[0]) == pytest.approx(n / np.linalg.norm(n))


# ---- refusals ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("sections, corners, loop, says", [
    ([square(50)], [0, 1, 2, 3], False, "at least 2 sections"),
    ([square(50), square(50, 9)], [0, 1, 2, 3], True, "at least 3 sections"),
    ([ring(50), ring(50, 9)], [5], False, "one corner makes no side"),
    ([square(50), square(50)], [0, 1, 2, 3], False, "lie on top of each other"),
    ([square(50), square(50, 9), square(50, 9), square(50, 20)], [0, 1, 2, 3], False, "are the same"),
    ([sofa(0, 1), sofa(90, 0)], [], False, "needs exactly 4 corners"),
    ([sofa(0, 1), sofa(90, 0)], [0, 1, 4, 6], False, "sides 0 and 2 need|sides 1 and 3 need")])
def test_what_cannot_be_a_body_is_refused(sections, corners, loop, says):
    with pytest.raises(ValueError, match=says):
        S.body(sections, corners, loop)


@pytest.mark.parametrize("curves, closed, says", [
    ([ring(50)], True, "at least 2 curves"), ([], False, "at least 2 curves"),
    ([[[0, 0, 0]], [[0, 0, 9], [5, 0, 9]]], False, "at least 2 points"),
    ([[[0, 0, 0], [9, 0, 0], [0, 0, 0]], ring(50, 9)], True, "at least 3 points")])
def test_what_cannot_be_a_skin_is_refused(curves, closed, says):
    with pytest.raises(ValueError, match=says):
        S.skin(curves, closed)


# ---- cured bugs ----------------------------------------------------------------------------------------------------------
def test_a_ring_of_three_sections_and_a_loop_of_three_points():
    sections = around([[-5, -5], [5, -5], [5, 5], [-5, 5]], 100, 3)
    b = S.body(sections, [0, 1, 2, 3], loop=True)
    for k, s in enumerate(b["sides"]):
        assert look(s, [0.0], b["at"])[:, 0] == pytest.approx(np.array(sections)[:, k], abs=1e-9)
    assert S.volume(b) == pytest.approx(mesh_volume(b), rel=1e-4)
    skin = S.skin([ring(50, 0, 3), ring(50, 90, 3)], closed=True)
    assert N.closed(skin) == (True, False) and look(skin, [0.0], [0.0])[0, 0] == pytest.approx([50, 0, 0])


def test_a_leaning_flat_end_may_come_with_rounded_coordinates():
    """A round post with its top turned by 20 degrees: pi r r h (1 + cos) / 2."""
    lean = math.radians(20)
    end = [[round(x * math.cos(lean), 2), round(y, 2), round(300 + x * math.sin(lean), 2)] for x, y, _ in ring(80, 0, 12)]
    b = S.body([ring(80, 0, 12), end], [])
    assert b["caps"] == [None, None]
    assert S.volume(b) == pytest.approx(math.pi * 80 * 80 * 300 * (1 + math.cos(lean)) / 2, rel=5e-4)


# ---- points spaced otherwise from section to section -----------------------------------------------------
EVEN = np.linspace(-1, 1, 13)
BUNCHED = np.array([-1, -0.99, -0.97, -0.93, -0.86, -0.7, -0.4, 0, 0.3, 0.6, 0.85, 0.97, 1])


def tipped(xs, high, z):
    """An outline with a flat bottom and a bulging top from tip to tip."""
    return [[200 * x, high * (1 - x ** 4), z] for x in xs] + [[60, -30, z], [-60, -30, z]]


def test_a_section_with_bunched_points_does_not_weave():
    p = np.array([tipped(EVEN, 40, 0), tipped(BUNCHED, 15, 80), tipped(EVEN, 40, 160)])
    looks = []
    for even in (False, True):
        b = S.body(p, [0, 12], even=even)
        q = S.sampled(b["sides"][0], np.linspace(0, 1, 4001), [b["at"][1]])[0]
        looks.append(((np.diff(q[:, 0]) < 0).any(), abs(q[:, 1] - 15 * (1 - (q[:, 0] / 200) ** 4)).max()))
        for x in p[1][:13]:                                  # the given points stay on it
            i = np.linalg.norm(q - x, axis=1).argmin()
            assert min(np.linalg.norm(np.cross(x - q[a], q[a + 1] - q[a])) / np.linalg.norm(q[a + 1] - q[a]) for a in (max(i - 1, 0), min(i, 3999))) < 1e-3
    assert looks[0][0] and not looks[1][0] and looks[1][1] < 0.25


def test_sections_with_points_spaced_alike_stay_as_they_were():
    p = np.array([tipped(EVEN, 40, 0), tipped(EVEN, 15, 80), tipped(EVEN, 40, 160)])
    assert S.body(p, [0, 12])["sides"] == S.body(p, [0, 12], even=True)["sides"]
