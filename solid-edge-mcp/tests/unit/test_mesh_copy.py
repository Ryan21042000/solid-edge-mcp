"""mesh_copy: distances between a triangle mesh and the body rebuilt from it (no Solid Edge)."""
import numpy as np
import pytest

from solid_edge_mcp.se import design, mesh_copy as mc


def box(a, b):
    x, y, z = zip(a, b)
    p = np.array([[x[i], y[j], z[k]] for k in (0, 1) for j in (0, 1) for i in (0, 1)], float)
    q = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return np.array([p[[r[0], r[i], r[i + 1]]] for r in q for i in (1, 2)])


def tube(r, h, n):
    t = np.arange(n) * 2 * np.pi / n
    lo = np.c_[r * np.cos(t), r * np.sin(t), 0 * t]
    hi, k = lo + [0, 0, h], np.roll(np.arange(n), -1)
    o, u = np.zeros((n, 3)), np.tile([0, 0, h], (n, 1)).astype(float)
    return np.concatenate([np.stack(x, 1) for x in ((lo, lo[k], hi[k]), (lo, hi[k], hi), (o, lo[k], lo), (u, hi, hi[k]))])


def test_volume_of_a_box_anywhere():
    assert mc.volume(box((1000, 5, 5), (1010, 25, 35))) == pytest.approx(6000)


def test_distances_to_a_box():
    b = box((0, 0, 0), (10, 20, 30))
    d = mc.distances([[5, 10, 33], [5, 10, 29], [13, 24, 15], [-1, -2, -2], [5, 5, 0]], b)
    assert d == pytest.approx([3, 1, 5, 3, 0])


def test_distances_do_not_depend_on_how_many_triangles_are_looked_at_first():
    t = tube(20, 200, 90)                                    # long thin triangles: the nearest middle isn't the nearest triangle
    p = np.random.default_rng(3).uniform([-30, -30, -10], [30, 30, 210], (300, 3))
    every = np.array([np.linalg.norm(q - mc._on(np.repeat(q[None], len(t), 0), t), axis=1).min() for q in p])
    assert mc.distances(p, t) == pytest.approx(every, abs=1e-9)
    place, which = mc.closest(p, t)
    assert np.allclose(mc._on(p, t[which]), place) and np.linalg.norm(p - place, axis=1) == pytest.approx(every, abs=1e-9)
    for guess in (which, np.zeros(len(p), int)):             # a good and a useless guess: the same answer
        assert np.linalg.norm(p - mc.closest(p, t, guess)[0], axis=1) == pytest.approx(every, abs=1e-9)


def test_gaps_of_the_same_and_of_a_moved_shape():
    rough, fine = tube(20, 50, 24), tube(20, 50, 360)
    g = mc.gaps(rough, fine)
    assert g["corners_max"] < 0.001 and 0.1 < g["back_max"] < 0.18 and 100.5 < g["volume_pct"] < 101.5
    g = mc.gaps(rough, fine + [0, 0, 2])
    assert g["corners_max"] == pytest.approx(2) and g["back_max"] == pytest.approx(2, abs=0.02)


def test_gaps_see_something_too_much():
    a = box((0, 0, 0), (100, 100, 10))
    g = mc.gaps(a, np.concatenate([a, box((40, 40, 10), (60, 60, 15))]))
    assert g["corners_max"] == 0 and g["back_max"] > 4.9


def test_depth_of_facets():
    assert mc.depth(box((0, 0, 0), (10, 20, 30))) == 0
    r, n = 20.0, 24
    sag = r * (1 - np.cos(np.pi / n))
    assert sag < mc.depth(tube(r, 50, n)) < 3 * sag


def test_loose_chips_go():
    a, chip = box((0, 0, 0), (100, 100, 10)), box((200, 0, 0), (204, 4, 4))
    t, notes = mc.without_chips(np.concatenate([a, chip]))
    assert len(t) == 12 and len(notes) == 1 and "64 mm3" in notes[0]
    t, notes = mc.without_chips(np.concatenate([a, box((200, 0, 0), (240, 40, 4))]))
    assert len(t) == 24 and not notes


def test_mirror_pairs():
    have = ["LEG", "RAIL", "GLIDE"]
    assert design.mirror_pairs(["leg", "GLIDE"], [" LEG R ", "GLIDE R"], have) == [("leg", "LEG R"), ("GLIDE", "GLIDE R")]
    for a, b, says in ((["LEG"], ["A", "B"], "pairs"), ([], [], "pairs"), (["LEG", "ARM"], ["A", "B"], "ARM"), (["LEG"], ["rail"], "already"),
                       (["LEG", "RAIL"], ["A", "a"], "more than once"), (["LEG"], [" "], "empty")):
        with pytest.raises(ValueError, match=says):
            design.mirror_pairs(a, b, have)
