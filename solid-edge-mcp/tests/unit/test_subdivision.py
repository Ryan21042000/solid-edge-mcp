"""Subdivision tools: the parts that need no Solid Edge."""
import numpy as np
import pytest

from solid_edge_mcp.se import subdivision as sd
from solid_edge_mcp.tools import subdivision as tool


def grid(nx: int, ny: int, open_: bool = True) -> sd.Cage:
    pts = np.array([[x * 100.0, y * 100.0, 0.0] for y in range(ny + 1) for x in range(nx + 1)])
    w = nx + 1
    return sd.Cage(pts, [[y * w + x, y * w + x + 1, (y + 1) * w + x + 1, (y + 1) * w + x] for y in range(ny) for x in range(nx)], {})


def cube() -> sd.Cage:
    p = np.array([[x, y, z] for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)], float) * 100
    return sd.Cage(p, [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]], {})


def test_the_surface_goes_through_the_given_places_and_the_rest_stays():
    c = cube()
    want = {7: np.array([90.0, 80, 120]), 0: np.array([-60.0, -60, -60])}
    to = sd.solve(c, want)
    on = sd.Cage(to, c.faces, c.creases).surface()
    assert np.allclose(on[7], want[7]) and np.allclose(on[0], want[0])
    assert np.allclose(np.delete(to, [0, 7], axis=0), np.delete(c.points, [0, 7], axis=0))


def test_on_the_cage_the_points_themselves_go():
    to = sd.solve(cube(), {3: np.array([1.0, 2, 3])}, "cage")
    assert to[3].tolist() == [1, 2, 3]


def test_places_in_inches_with_holes_and_a_mirror():
    now = cube().points
    want = tool.wanted([[7, 5, None, 2]], now, 25.4, {"x": 0})
    assert set(want) == {6, 7}
    assert np.allclose(want[7], [127, 100, 50.8]) and np.allclose(want[6], [-127, 100, 50.8])


def test_a_quarter_of_the_points_is_enough_with_two_mirror_planes():
    want = tool.wanted([[7, 90, 80, 70]], cube().points, 1.0, {"x": 0, "y": 0})
    assert sorted(p.tolist() for p in want.values()) == [[-90, -80, 70], [-90, 80, 70], [90, -80, 70], [90, 80, 70]]


def test_the_smooth_box_tells_the_swelling_between_the_points():
    c = cube()
    lo, hi = c.smooth_box()
    assert hi[0] < c.points[:, 0].max() and np.allclose(lo, [-x for x in hi], atol=.01)
    assert np.allclose(np.array(c.smooth_box(25.4)) * 25.4, [lo, hi], atol=.05)
    assert hi[0] > c.surface()[:, 0].max()


def test_a_point_on_the_mirror_plane_stays_on_it():
    want = tool.wanted([[2, 230, 50, 10]], grid(4, 1).points, 1.0, {"x": 200})
    assert list(want) == [2] and want[2].tolist() == [200, 50, 10]


@pytest.mark.parametrize("rows, mirror, said", [
    ([[8, 0, 0, 0]], None, "0 to 7"), ([[1.5, 0, 0, 0]], None, "0 to 7"), ([[1, 0, 0]], None, "each point"),
    ([[1, 0, 0, 0], [1, 0, 0, 5]], None, "twice"), ([[1, 0, 0, 0]], {"x": 30}, "not symmetrical")])
def test_wrong_points_are_named(rows, mirror, said):
    with pytest.raises(ValueError, match=said):
        tool.wanted(rows, cube().points, 1.0, mirror)


def test_directions_with_a_few_digits_are_made_square():
    u, v, w = sd.square([.92, .39, .05], [-.392, .92, .0365])                    # a leaning pillow, two digits
    assert abs(np.array([u, v, w]) @ np.array([u, v, w]).T - np.eye(3)).max() < 1e-12 and np.linalg.det([u, v, w]) > 0
    with pytest.raises(ValueError, match="80.0 degrees"):
        sd.square([1, 0, 0], [np.cos(np.radians(80)), np.sin(np.radians(80)), 0])


def test_turning_follows_the_right_hand():
    q = sd.turned(np.array([[10.0, 0, 5]]), np.zeros(3), np.array([0.0, 0, 1]), 90)
    assert np.allclose(q, [[0, 10, 5]])


def test_rims():
    assert sd.borders(cube()) == []
    assert [len(r) for r in sd.borders(grid(3, 2))] == [10]
    tube = cube()
    tube.faces = tube.faces[2:]
    assert sorted(len(r) for r in sd.borders(tube)) == [4, 4]


def test_bridge_pairs_the_corners_that_lie_the_same_way():
    a = np.array([[-1.0, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]])
    b = np.array([[2.0, 2, 9], [-2, 2, 9], [-2, -2, 9], [2, -2, 9]])
    p, q = sd.pair_up(a, b)
    assert np.allclose(np.sign(p[:2]), np.sign(q[:2]))




def test_one_helper_line_crosses_every_way():
    lines = [(o, ax, k, 10.0) for k, (o, ax) in enumerate(sd.slants(np.array([.3, 0, 1]), .5))]
    r = np.random.default_rng(0)
    ways = [*np.eye(3), *-np.eye(3), *(ax for _, ax, *_ in lines), *(r.normal(size=(300, 3)))]
    for d in ways:
        d, at = d / np.linalg.norm(d), np.array([.3, 0, 1]) + (r.random(3) - .5) * .5
        n, k = sd.sight(at, d, lines)
        assert abs(n @ d) < 1e-9
        ax = lines[k][1]
        through = lines[k][0]
        t, s = np.linalg.lstsq(np.array([n, -ax]).T, through - at, rcond=None)[0]
        assert np.allclose(at + t * n, through + s * ax)                    # seen along n the line passes over the place
        assert abs(ax @ np.cross(d, n)) > .1                              # and crosses the way
