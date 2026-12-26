"""Outlines where planes cut through a body: made from triangles, checked against the shape they came from."""
import math

import numpy as np
import pytest

from solid_edge_mcp.se import mesh_copy, section


def tube(r, h, n=32, cap=True, flip=False):
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    p = np.stack([r * np.cos(a), r * np.sin(a), 0 * a], 1)
    q, up = np.roll(p, -1, 0), np.array([0, 0, h])
    t = [x for i in range(n) for x in ((p[i], q[i], q[i] + up), (p[i], q[i] + up, p[i] + up))]
    if cap:
        t += [x for i in range(n) for x in ((q[i], p[i], 0 * up), (p[i] + up, q[i] + up, up))]
    t = np.array(t, float)
    return t[:, ::-1] if flip else t


def box(x, y, z):
    c = np.array([[i, j, k] for i in (0, x) for j in (0, y) for k in (0, z)], float)
    q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return np.array([c[[a[0], a[i], a[i + 1]]] for a in q for i in (1, 2)])


def test_a_hollow_tube_is_two_circles_with_the_full_diameter():
    t = np.concatenate([tube(20, 100), tube(15, 100, flip=True)])
    for z in (0.5, 50, 77.3):
        s = section.sections(t, "top", [z])[0]["outlines"]
        assert [round(o["circle"]["diameter"], 3) for o in s] == [40, 30]
        assert "opening" not in s[0] and s[1]["opening"]
        assert np.allclose(s[0]["circle"]["center_3d"], [0, 0, z], atol=1e-3)


def test_a_box_has_four_corners_on_every_plane():
    for plane, size, at in (("top", (30, 20), 5), ("front", (30, 10), 7), ("right", (20, 10), 29)):
        o, = section.sections(box(30, 20, 10), plane, [at])[0]["outlines"]
        assert len(o["outline"]) == 4 and np.allclose(o["max"], size) and o["closed"]
    s = section.sections(box(30, 20, 10), "top", [50])[0]
    assert not s["outlines"] and "0.000 to 10.000" in s["note"]


def test_arcs_and_lines_of_a_rounded_block():
    a = np.linspace(0, math.pi / 2, 9)
    rim = np.concatenate([np.array(c) + 5 * np.stack([np.cos(a + k), np.sin(a + k)], 1) for c, k in (
        ((25, 15), 0), ((5, 15), math.pi / 2), ((5, 5), math.pi), ((25, 5), 1.5 * math.pi))])
    p, q = np.c_[rim, 0 * rim[:, 0]], np.roll(np.c_[rim, 0 * rim[:, 0]], -1, 0)
    t = np.array([x for i in range(len(p)) for x in ((p[i], q[i], q[i] + [0, 0, 9]), (p[i], q[i] + [0, 0, 9], p[i] + [0, 0, 9]))])
    o, = section.sections(t, "top", [4], tol=0.05)[0]["outlines"]
    assert len(o["outline"]) == 8
    assert sorted(round(c[2], 3) for c in o["outline"] if len(c) > 2 and abs(c[2]) > 1e-3) == pytest.approx([math.tan(math.pi / 8)] * 4, abs=0.01)


def test_even_points_start_on_the_right_and_run_counter_clockwise():
    o, = section.sections(tube(20, 100), "top", [50], points=8)[0]["outlines"]
    assert np.allclose(o["points_3d"][0], [20, 0, 50], atol=1e-3) and np.allclose(o["points_3d"][2], [0, 20, 50], atol=0.05)
    assert np.allclose(np.linalg.norm(np.array(o["points_3d"])[:, :2], axis=1), 20)


def test_a_tilted_plane():
    o, = section.sections(tube(20, 100), {"point": [0, 0, 50], "normal": [1, 0, 1]}, [0], points=4)[0]["outlines"]
    p = np.array(o["points_3d"])
    assert np.allclose(p[:, 0] + p[:, 2], 50, atol=1e-6) and np.ptp(p[:, 0]) == pytest.approx(40, abs=0.2)
    with pytest.raises(ValueError, match="normal"):
        section.frame({"point": [0, 0, 0]})


def test_an_open_shell_gives_open_lines_and_can_be_closed():
    t = tube(20, 100, cap=False)
    assert not any(o["closed"] for o in section.sections(t, "front", [3])[0]["outlines"])
    c, notes = mesh_copy.capped(t)
    assert len(notes) == 2 and mesh_copy.volume(c) == pytest.approx(mesh_copy.volume(tube(20, 100)))
    assert len(mesh_copy.capped(c)[0]) == len(c)
    lifted = t.copy()
    lifted[np.isclose(t[:, :, 2], 100) & (t[:, :, 0] > 0)] += [0, 0, 5]
    with pytest.raises(ValueError, match="not flat"):
        mesh_copy.capped(lifted)


def test_faces_that_share_no_corners_still_give_one_closed_outline():
    lower, upper = tube(20, 40, n=32, cap=False), tube(20, 40, n=20, cap=False)
    side = lower[lower[:, :, 0].mean(1) > 0], upper[upper[:, :, 0].mean(1) < 0]
    o, = section.sections(np.concatenate(side), "top", [11], tol=0.5)[0]["outlines"]
    assert o["closed"] and o["circle"]["diameter"] == pytest.approx(40, abs=0.2)
    o, = section.sections(side[0], "top", [11], tol=0.5)[0]["outlines"]
    assert not o["closed"]
    k = [np.array([[0, 0, 0], [5, 0, 0]], float), np.array([[9, 9, 0], [5, 0.01, 0]], float)]
    (p, closed), = section.joined([(x, False) for x in k], 0.1)
    assert not closed and len(p) == 4 and np.allclose(p[[0, -1]], [[0, 0, 0], [9, 9, 0]])
