"""Bars along a path (no Solid Edge): the path, the directions and sections along it, straight runs with round or mitred corners.
Checked against circles, helices and quarter turns, and with the rule of Pappus: volume = area of the section x length of its middle."""
import math

import numpy as np
import pytest

from solid_edge_mcp.se import nurbs as N
from solid_edge_mcp.se import skin, spine

X, Y, Z = np.eye(3)
S_CURVE = [[0, 0, 0], [100, 50, 0], [200, -50, 0], [300, 0, 0]]
S_IN_SPACE = [[0, 0, 0], [100, 50, 30], [200, -50, 60], [300, 0, 200]]


# ---- paths and bars with known numbers -----------------------------------------------
def circle(r, n=24, z=0.0):
    return [[r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n), z] for k in range(n)]


def helix(r, pitch, turns, n):
    return [[r * math.cos(2 * math.pi * turns * k / n), r * math.sin(2 * math.pi * turns * k / n), pitch * turns * k / n] for k in range(n + 1)]


def quarter(d, e, v):
    """v after a quarter turn that takes the direction d to e."""
    return v - (v @ d) * d - (v @ e) * e + (v @ d) * e - (v @ e) * d


def measured(path):
    """The length of the path, by many short steps."""
    p, _ = path(np.linspace(0, 1, 20001))
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())


def bar(points, section="round", size=20.0, turns=(0.0,), up=None, loop=False, run_on=(0.0, 0.0), sizes=None):
    """(path, skins) of a smooth bar."""
    path = spine.Path(points, loop)
    shapes = [spine.shape(section, s) for s in (sizes or [size])]
    return path, spine.along(path, np.array([s[0] for s in shapes]), shapes[0][1], np.array(turns, float), up, run_on)


def spots(s, us, vs):
    """Points of a surface at the shares us, vs of its parameters."""
    u0, u1, v0, v1 = N.domain(s)
    return np.array([N.point(s, u0 + (u1 - u0) * u, v0 + (v1 - v0) * v) for v in vs for u in us])


def widths(b):
    """(z, width) along the first edge of an upright square bar."""
    p = spots(b["sides"][0], [0.0], np.linspace(0, 1, 801))
    return p[:, 2], 2 * abs(p[:, 0])


# ---- values along the path --------------------------------------------------------------
def test_values_in_between_never_pass_the_given_ones():
    x, y = np.array([0, 0.1, 0.15, 0.5, 0.8, 1.0]), np.array([50, 50, 20, 40, 40, 5.0])
    q = np.linspace(0, 1, 1001)
    v = spine.pchip(x, y, q)
    assert spine.pchip(x, y, x) == pytest.approx(y, abs=1e-12)
    for a, b, c, d in zip(x, x[1:], y, y[1:]):
        part = v[(q >= a) & (q <= b)]
        assert min(c, d) - 1e-9 <= part.min() and part.max() <= max(c, d) + 1e-9


@pytest.mark.parametrize("x", [[0, 1], [0, 0.02, 1], [0, 0.3, 0.31, 0.9, 1]])
def test_even_growth_stays_even(x):
    x, q = np.array(x, float), np.linspace(0, 1, 41)
    assert spine.pchip(x, np.stack([5 - 3 * x, 40 * x], 1), q) == pytest.approx(np.stack([5 - 3 * q, 40 * q], 1), abs=1e-9)


def test_the_slope_at_a_point_is_the_harmonic_mean_of_both_sides():
    """0, 1, 4 at even steps: slopes 1 and 3, in between 2 x 1 x 3 / (1 + 3), the same from both sides."""
    f = lambda t: float(spine.pchip(np.array([0, 1, 2.0]), np.array([0, 1, 4.0]), np.array([t]))[0])                # noqa: E731
    assert (f(1) - f(1 - 1e-6)) / 1e-6 == pytest.approx(1.5, abs=1e-4)
    assert (f(1 + 1e-6) - f(1)) / 1e-6 == pytest.approx(1.5, abs=1e-4)


def test_values_around_a_ring_close_without_a_kink():
    x, y = np.array([0, 0.2, 0.5, 0.7]), np.array([10, 30, 20, 5.0])
    f = lambda t: float(spine.pchip(x, y, np.array([t]), loop=True)[0])                                             # noqa: E731
    assert f(1 - 1e-12) == pytest.approx(10) and f(0) == 10
    assert (f(1e-6) - f(0)) / 1e-6 == pytest.approx((f(1 - 1e-12) - f(1 - 1e-6)) / 1e-6, abs=1e-2)


# ---- the path ------------------------------------------------------------------------------
def test_a_straight_path_is_measured_by_its_length_however_uneven_its_points():
    way = np.array([2, -1, 2]) / 3
    path = spine.Path([k * way for k in (0, 0.5, 700, 701, 2000)])
    p, w = path(np.array([0, 0.25, 0.5, 1.0]))
    assert path.length == pytest.approx(2000)
    assert p == pytest.approx(np.outer([0, 500, 1000, 2000], way), abs=0.01) and w == pytest.approx(np.tile(way, (4, 1)), abs=1e-9)


def test_a_ring_through_points_of_a_circle():
    path = spine.Path(circle(300), loop=True)
    s = np.linspace(0, 1, 50)
    p, w = path(s)
    assert path.length == pytest.approx(600 * math.pi, rel=1e-5)
    assert p == pytest.approx(np.stack([300 * np.cos(2 * math.pi * s), 300 * np.sin(2 * math.pi * s), 0 * s], 1), abs=0.02)
    assert w == pytest.approx(np.stack([-np.sin(2 * math.pi * s), np.cos(2 * math.pi * s), 0 * s], 1), abs=1e-3)
    again, _ = path(s + 2)
    assert again == pytest.approx(p, abs=1e-6)


def test_a_helix_has_its_known_length_and_climbs_evenly():
    path = spine.Path(helix(100, 60, 2, 32))
    p, _ = path(np.linspace(0, 1, 101))
    assert path.length == pytest.approx(2 * math.hypot(200 * math.pi, 60), rel=5e-5)
    assert np.hypot(p[:, 0], p[:, 1]) == pytest.approx(np.full(101, 100.0), abs=0.1)
    assert p[:, 2] == pytest.approx(np.linspace(0, 120, 101), abs=0.05)


def test_past_its_ends_a_path_runs_on_straight():
    path = spine.Path(S_IN_SPACE)
    p, w = path(np.array([-0.2, 0, 1, 1.1]))
    assert p[0] == pytest.approx(p[1] - 0.2 * path.length * w[1], abs=1e-9) and w[0] == pytest.approx(w[1])
    assert p[3] == pytest.approx(p[2] + 0.1 * path.length * w[2], abs=1e-9) and w[3] == pytest.approx(w[2])
    assert p[1:3] == pytest.approx(np.array(S_IN_SPACE, float)[[0, 3]], abs=1e-9)


def test_a_path_from_the_other_end_or_in_the_mirror():
    s = np.linspace(0, 1, 41)
    there, back = spine.Path(S_IN_SPACE), spine.Path(S_IN_SPACE[::-1])
    assert back(1 - s)[0] == pytest.approx(there(s)[0], abs=1e-3) and back(1 - s)[1] == pytest.approx(-there(s)[1], abs=1e-3)
    mirror = spine.Path([[-x, y, z] for x, y, z in S_IN_SPACE])
    assert mirror(s)[0] == pytest.approx(there(s)[0] * [-1, 1, 1], abs=1e-9)


def test_points_that_are_nearly_in_line_make_a_nearly_straight_path():
    path = spine.Path([[0, 0, 0], [500, 0.01, 0], [1000, -0.01, 0.01], [1500, 0, 0], [2000, 0.01, 0]])
    p, _ = path(np.linspace(0, 1, 201))
    assert path.length == pytest.approx(2000, abs=1e-3) and abs(p[:, 1:]).max() < 0.03


# ---- directions --------------------------------------------------------------------------------
@pytest.mark.parametrize("name, points, up, want", [
    ("lying", S_CURVE, None, Z), ("climbing", S_IN_SPACE, None, Z), ("upright", [[0, 0, 0], [0, 0, 300], [0, 10, 600]], None, Y),
    ("in the plane of y and z", [[0, 0, 0], [0, 0, 300], [0, 200, 450], [0, 500, 450]], None, X),
    ("up as given", S_CURVE, [0.0, 1.0, 5.0], np.array([0, 1, 5]) / math.sqrt(26))])
def test_sections_stand_square_with_b_as_near_to_up_as_that_allows(name, points, up, want):
    path = spine.Path(points)
    s = np.linspace(0, 1, 60)
    _, w = path(s)
    a, b = spine.directions(path, s, up)
    assert a == pytest.approx(np.cross(w, b), abs=1e-9)                       # right = way x up
    square = want - (w @ want)[:, None] * w                                  # up, square to the way
    assert b == pytest.approx(square / np.linalg.norm(square, axis=1)[:, None], abs=1e-9)


R = 200.0
TURNS = [math.pi / 2 * k / 12 for k in range(13)]
EVERY_WAY = [[x, 0, 0] for x in range(-250, 0, 25)] + [[R * math.sin(a), 0, R - R * math.cos(a)] for a in TURNS] + \
    [[R, R - R * math.cos(a), R + R * math.sin(a)] for a in TURNS[1:]] + [[R, R + y, 2 * R] for y in range(25, 251, 25)]


def test_where_no_direction_stays_clear_the_sections_are_carried_along_without_turning():
    """Along x, a quarter turn up to z, another one to y: what was up is turned with the path twice, nothing else."""
    a, b = spine.directions(spine.Path(EVERY_WAY), np.array([0.0, 1.0]))
    assert b[1] == pytest.approx(quarter(Z, Y, quarter(X, Z, b[0])), abs=0.02)
    assert a[1] == pytest.approx(np.cross(Y, b[1]), abs=0.02)


def test_directions_that_cannot_be_are_refused():
    with pytest.raises(ValueError, match="runs along the path somewhere"):
        spine.directions(spine.Path(EVERY_WAY), np.array([0.0]), [0, 0, 1])
    ring = [[0, 0, 0], [1, 0, 0], [2, 0, 0], [2, 1, 0], [2, 2, 0], [2, 2, 1], [2, 2, 2], [1, 2, 2], [0, 2, 2], [0, 1, 2], [0, 0, 2], [0, 0, 1]]
    with pytest.raises(ValueError, match="this closed path turns every way: give `up`"):
        spine.directions(spine.Path(150 * np.array(ring), loop=True), np.array([0.0]))


# ---- cross-sections --------------------------------------------------------------------------------
def test_right_up_and_a_clockwise_turn_as_seen_along_the_path():
    """Looking along y with z up, right is x. Turned by 90 degrees, right goes down and up goes right."""
    path = spine.Path([[0, 0, 0], [0, 500, 0]])
    shape = np.array([[[10.0, 0.0], [0.0, 3.0]]])
    assert spine.sections(path, shape, np.zeros(1), np.zeros(1))[0] == pytest.approx(np.array([[10, 0, 0], [0, 0, 3]]), abs=1e-9)
    assert spine.sections(path, shape, np.full(1, 90.0), np.zeros(1))[0] == pytest.approx(np.array([[0, 0, -10], [3, 0, 0]]), abs=1e-9)


def test_an_outline_with_an_arc_keeps_its_points_on_the_arc():
    """A slot 40 x 20: two straight sides, two half circles (bulge 1)."""
    pts, corners = spine.outline([[-10, -10], [10, -10, 1], [10, 10], [-10, 10, 1]])
    assert [pts[c].tolist() for c in corners] == [[-10, -10], [10, -10], [10, 10], [-10, 10]]
    out = pts[abs(pts[:, 0]) > 10 + 1e-9]
    assert len(out) > 20 and np.hypot(abs(out[:, 0]) - 10, out[:, 1]) == pytest.approx(np.full(len(out), 10.0))


@pytest.mark.parametrize("section, size, area", [("round", 20, math.pi * 100), ("round", [30, 12], math.pi * 90), ("rect", [30, 12], 360),
                                                 ("rect", 20, 400)])
def test_a_section_has_the_size_it_is_given(section, size, area):
    p, corners = spine.shape(section, size)
    w, h = size if isinstance(size, list) else (size, size)
    assert np.ptp(p, axis=0) == pytest.approx([w, h]) and p.max(0) == pytest.approx([w / 2, h / 2])
    x, y = np.concatenate([p, p[:1]]).T
    shoelace = float((x[:-1] * y[1:] - x[1:] * y[:-1]).sum()) / 2
    assert shoelace == pytest.approx(area, rel=0.012) and len(corners) == (4 if section == "rect" else 0)


@pytest.mark.parametrize("size", [0, -5, [20, 0], [-1, 20]])
def test_a_section_without_a_size_is_refused(size):
    with pytest.raises(ValueError, match="must be > 0"):
        spine.shape("rect", size)


# ---- bars: volume = area x length ---------------------------------------------------------------------
@pytest.mark.parametrize("name, points, section, size, area, turns, loop", [
    ("an S", S_CURVE, "round", 20, math.pi * 100, [0], False),
    ("an S that leaves its plane", S_IN_SPACE, "rect", [30, 12], 360, [0], False),
    ("the same, twisted on the way", S_IN_SPACE, "rect", [30, 12], 360, [0, 90, 180, 400], False),
    ("two metres, 3 mm thick", [[0, 0, 0], [1000, 3, 0], [2000, 0, 0]], "round", 3, math.pi * 2.25, [0], False),
    ("a helix", helix(100, 60, 2, 32), "round", 20, math.pi * 100, [0], False),
    ("two different ends of one bend", [[0, 0, 0], [0, 0, 300], [100, 0, 500], [300, 0, 600]], "rect", [40, 20], 800, [30], False),
    ("a ring", circle(100), "rect", [40, 10], 400, [0], True),
    ("a ring as thick as it can be", circle(100), "round", 199, math.pi * 99.5 ** 2, [0], True),
    ("a ring that leaves its plane", [[100, 0, 0], [0, 100, 30], [-100, 0, 0], [0, -100, 30]], "rect", [20, 10], 200, [0], True)])
def test_a_bar_has_the_volume_of_pappus(name, points, section, size, area, turns, loop):
    path, b = bar(points, section, size, turns, loop=loop)
    assert skin.volume(b) == pytest.approx(area * measured(path), rel=2e-4)
    assert skin.folds(b) is None


@pytest.mark.parametrize("turn, out", [(0, 15), (90, 0), (180, -15)])
def test_a_ring_with_its_section_beside_the_path(turn, out):
    """The middle of the section runs on a circle that much larger (Pappus). Seen along the path, right is outwards."""
    section = [[5, -5], [25, -5], [25, 5], [5, 5]]
    _, b = bar(circle(100), section, None, [turn], loop=True)
    assert skin.volume(b) == pytest.approx(2 * math.pi * (100 + out) * 200, rel=1e-4)


def test_running_on_past_the_ends_adds_straight_pieces():
    path, b = bar(S_CURVE, "rect", [30, 12], run_on=(40.0, 15.0))
    assert skin.volume(b) == pytest.approx(360 * (measured(path) + 55), rel=1e-4)
    p = spots(b["sides"][0], [0.0, 1.0], [0.0, 1.0])
    start, way = (x[0] for x in path(np.zeros(1)))
    assert (p[:2] - start) @ way == pytest.approx([-40, -40], abs=1e-6)


def test_a_smooth_taper_is_a_cone():
    _, b = bar([[0, 0, 0], [0, 0, 700]], sizes=[40, 25])
    assert skin.volume(b) == pytest.approx(math.pi * 700 / 12 * (1600 + 1000 + 625), rel=2e-5)


@pytest.mark.parametrize("turn", [90, 360, -270])
def test_the_edges_of_a_twisted_bar_are_helices(turn):
    """Clockwise as seen along z: right-handed about it."""
    _, b = bar([[0, 0, 0], [0, 0, 700]], "rect", [40, 24], [0, turn])
    for s in b["sides"]:
        x, y, z = spots(s, [0.0], np.linspace(0, 1, 201)).T
        back = (x + 1j * y) * np.exp(-1j * np.radians(turn) * z / 700)
        assert abs(back - back[0]).max() < 0.012 and abs(back[0]) == pytest.approx(math.hypot(20, 12))


def test_the_skin_of_a_round_ring_stays_at_its_distance_from_the_middle_line():
    _, b = bar(circle(100), "round", 40, loop=True)
    x, y, z = spots(b["sides"][0], np.linspace(0, 1, 24), np.linspace(0, 1, 97)).T
    assert np.hypot(np.hypot(x, y) - 100, z) == pytest.approx(np.full(len(x), 20.0), abs=0.012)


def test_the_edges_of_a_lying_s_stay_at_half_the_width_beside_it():
    path, b = bar(S_CURVE, "rect", [30, 12])
    line = path(np.linspace(0, 1, 8001))[0]
    for s in b["sides"]:
        p = spots(s, [0.0], np.linspace(0.02, 0.98, 60))
        assert abs(p[:, 2]) == pytest.approx(np.full(60, 6.0), abs=0.012)
        beside = np.linalg.norm(p[:, None, :2] - line[None, :, :2], axis=2).min(1)
        assert beside == pytest.approx(np.full(60, 15.0), abs=0.015)


@pytest.mark.parametrize("change", ["from the other end", "in the mirror"])
def test_the_same_bar_from_the_other_end_and_in_the_mirror(change):
    sizes, points = [30, 40, 22, 35], S_IN_SPACE
    _, a = bar(points, "rect", sizes=sizes)
    _, b = bar(points[::-1] if change == "from the other end" else [[-x, y, z] for x, y, z in points], "rect",
               sizes=sizes[::-1] if change == "from the other end" else sizes)
    assert skin.volume(b) == pytest.approx(skin.volume(a), rel=1e-4)
    boxes = [np.concatenate([spots(s, np.linspace(0, 1, 5), np.linspace(0, 1, 60)) for s in x["sides"]]) for x in (a, b)]
    low, high = boxes[0].min(0), boxes[0].max(0)
    if change == "in the mirror":
        low[0], high[0] = -high[0], -low[0]
    assert boxes[1].min(0) == pytest.approx(low, abs=0.1) and boxes[1].max(0) == pytest.approx(high, abs=0.1)


# ---- straight runs with bends -------------------------------------------------------------------------------
def test_a_rounded_corner():
    first, arc, last = spine.bends([[0, 0, 0], [0, 0, 500], [300, 0, 500]], 50)
    assert first["b"] == pytest.approx([0, 0, 450]) and last["a"] == pytest.approx([50, 0, 500])
    assert arc["center"] == pytest.approx([50, 0, 450]) and arc["angle"] == pytest.approx(math.pi / 2)
    assert spine.turned(first["way"], arc["axis"], arc["angle"]) == pytest.approx(last["way"], abs=1e-12)


def test_a_bend_touches_the_runs_on_both_sides_wherever_they_point():
    points, radii = [[0, 0, 0], [200, 30, 50], [250, 300, -40], [500, 310, 200]], [40, 70]
    runs = spine.bends(points, radii)
    assert [r["kind"] for r in runs] == ["line", "arc", "line", "arc", "line"]
    for before, arc, after in zip(runs, runs[1:], runs[2:]):
        if arc["kind"] == "arc":
            assert arc["a"] == pytest.approx(before["b"]) and arc["b"] == pytest.approx(after["a"])
            for p, way in ((arc["a"], before["way"]), (arc["b"], after["way"])):
                assert math.dist(p, arc["center"]) == pytest.approx(arc["radius"]) and (p - arc["center"]) @ way == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("loop", [False, True])
def test_every_bend_makes_the_path_shorter_by_its_corner(loop):
    """r (2 tan(half the turn) - turn) for each."""
    points, radii = np.array([[0, 0, 0], [400, 0, 0], [400, 300, 0], [100, 500, 0]], float), [30, 50, 20, 25] if loop else [50, 20]
    runs = spine.bends(points, radii, loop)
    closed = np.concatenate([points, points[:1]]) if loop else points
    ways = np.diff(closed, axis=0)
    legs = np.linalg.norm(ways, axis=1)
    ways = ways / legs[:, None]
    pairs = zip(np.roll(ways, 1, 0), ways) if loop else zip(ways, ways[1:])
    saved = sum(r * (2 * math.tan(t / 2) - t) for r, t in zip(radii, (math.acos(a @ b) for a, b in pairs)))
    got = sum(math.dist(r["a"], r["b"]) if r["kind"] == "line" else r["radius"] * r["angle"] for r in runs)
    assert got == pytest.approx(legs.sum() - saved)


def test_a_bend_that_just_fits_and_one_that_does_not():
    points = [[0, 0, 0], [0, 0, 500], [300, 0, 500]]
    assert [r["kind"] for r in spine.bends(points, 300)] == ["line", "arc"]
    with pytest.raises(ValueError, match=r"from point 1 to 2 need 301\.0 mm, it is 300\.0 mm long"):
        spine.bends(points, 301)
    with pytest.raises(ValueError, match=r"from point 1 to 2 need 120\.0 mm, it is 100\.0 mm long"):
        spine.bends([[0, 0, 0], [300, 0, 0], [300, 100, 0], [0, 100, 0]], 60)


def test_points_on_a_straight_run_are_no_corners():
    runs = spine.bends([[0, 0, 0], [100, 0, 0], [350, 0, 0], [500, 0, 0]], [50, 50])
    assert len(runs) == 1 and (runs[0]["a"].tolist(), runs[0]["b"].tolist()) == ([0, 0, 0], [500, 0, 0])


def test_a_mitre_cuts_both_runs_at_the_same_angle():
    runs = spine.bends([[0, 0, 0], [400, 0, 0], [400, 300, 100]], 0)
    before, mitre, after = runs
    assert mitre["kind"] == "mitre" and mitre["at"].tolist() == [400, 0, 0]
    assert mitre["normal"] @ before["way"] == pytest.approx(mitre["normal"] @ after["way"]) == pytest.approx(math.cos(mitre["angle"] / 2))


@pytest.mark.parametrize("points, radius, says", [
    ([[0, 0, 0], [100, 0, 0], [1, 0, 0]], 10, "turns straight back at point 1"),
    ([[0, 0, 0], [100, 0, 0], [100, 100, 0]], [10, 20], "one for each of the 1 corners")])
def test_bends_that_cannot_be_are_refused(points, radius, says):
    with pytest.raises(ValueError, match=says):
        spine.bends(points, radius)


def test_turning_about_an_axis_is_right_handed():
    assert spine.turned(X, Z, math.pi / 2) == pytest.approx(Y, abs=1e-12)
    axis, v = np.array([1, 2, 2]) / 3, np.array([5.0, -3.0, 7.0])
    third = spine.turned(v, axis, 2 * math.pi / 3)
    assert third @ axis == pytest.approx(v @ axis) and np.linalg.norm(third) == pytest.approx(np.linalg.norm(v))
    assert v + third + spine.turned(third, axis, 2 * math.pi / 3) == pytest.approx(3 * (v @ axis) * axis)


@pytest.mark.parametrize("way, up, turn", [((0, 1, 0), None, 0), ((0, 0, 1), None, 25), ((0.6, 0, 0.8), (0, 1, 1), -40), ((0.1, 0, 0.995), None, 10)])
def test_a_straight_run_starts_with_the_same_directions_as_a_smooth_path(way, up, turn):
    way = np.array(way) / np.linalg.norm(way)
    a, b = spine.first_directions(way, up, turn)
    path = spine.Path([[0, 0, 0], 100 * way])
    p = spine.sections(path, np.array([[[1.0, 0.0], [0.0, 1.0]]]), np.array([float(turn)]), np.zeros(1), up)[0]
    assert a == pytest.approx(p[0], abs=1e-9) and b == pytest.approx(p[1], abs=1e-9)


def test_a_straight_run_along_up_is_refused():
    with pytest.raises(ValueError, match="`up` runs along the path"):
        spine.first_directions(Z, [0, 0, 1])


# ---- cured bugs ----------------------------------------------------------------------------------------------------------
def test_a_shoulder_leaves_the_bar_as_wide_as_given_on_both_sides():
    """A square post, 40 wide up to z = 200 and 30 from 201 on."""
    _, b = bar([[0, 0, z] for z in (0, 200, 201, 400)], "rect", sizes=[40, 40, 30, 30])
    z, w = widths(b)
    assert w[z <= 200] == pytest.approx(np.full((z <= 200).sum(), 40.0), abs=0.02)
    assert w[z >= 201] == pytest.approx(np.full((z >= 201).sum(), 30.0), abs=0.02)


@pytest.mark.parametrize("turn", [720, -3600])
def test_two_full_turns_between_two_points_are_not_lost(turn):
    _, b = bar([[0, 0, 0], [0, 0, 700]], "rect", [40, 24], [0, turn])
    x, y, z = spots(b["sides"][0], [0.0], np.linspace(0, 1, 401)).T
    back = (x + 1j * y) * np.exp(-1j * np.radians(turn) * z / 700)
    assert abs(back - back[0]).max() < 0.02


def test_carried_sections_start_with_z_up_too():
    path = spine.Path([[0, 0, 0], [300, 0, 0], [400, 0, 300], [400, 0, 600], [400, 300, 700]])
    way = path(np.zeros(1))[1][0]
    _, b = spine.directions(path, np.zeros(1))
    square = Z - (way @ Z) * way
    assert b[0] == pytest.approx(square / np.linalg.norm(square), abs=1e-6)


def test_uneven_points_on_a_gentle_bow_keep_the_bow():
    """The cure for tight corners (steps by the root of the chords) must not reach paths like this one: it is 24 mm off here."""
    bow = lambda x: 60 * (1 - (x / 1000 - 1) ** 2)                                                                 # noqa: E731
    p, _ = spine.Path([[x, bow(x), 0] for x in (0, 50, 400, 450, 1300, 2000)])(np.linspace(0, 1, 201))
    assert p[:, 1] == pytest.approx(bow(p[:, 0]), abs=0.1)


def test_a_smooth_path_stays_near_its_points_beside_a_tight_corner():
    """Up 250, a corner of radius 20 given by three points, 380 across: the curve must not leave that line by more than half a corner."""
    points = np.array([[0, 0, 0], [0, 0, 250], [5.86, 0, 264.14], [20, 0, 270], [400, 0, 270]])
    p, _ = spine.Path(points)(np.linspace(0, 1, 801))
    a, d = points[:-1], np.diff(points, axis=0)
    t = np.clip(((p[:, None] - a) * d).sum(2) / (d * d).sum(1), 0, 1)
    assert np.linalg.norm(p[:, None] - a - t[..., None] * d, axis=2).min(1).max() < 10


def test_a_smooth_path_there_and_back_is_refused_with_its_reason():
    with pytest.raises(ValueError, match="turns straight back"):
        spine.Path([[0, 0, 0], [200, 0, 0], [0, 0, 0]])
