"""Catmull-Clark arithmetic (se/cage_math.py)."""
import numpy as np
import pytest

from solid_edge_mcp.se import cage_math as cm

CUBE = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
CUBE_F = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]


def test_one_step_of_a_cube():
    p, f, _ = cm.subdivide(CUBE, CUBE_F)
    assert len(p) == 8 + 12 + 6 and len(f) == 24
    assert np.allclose(np.abs(p[:8]), 5 / 9)                           # the known corner of the first step


def test_limit_is_what_many_steps_run_to():
    q, f, c = CUBE, CUBE_F, []
    for _ in range(6):
        q, f, c = cm.subdivide(q, f, c)
    assert np.allclose(cm.limit_matrix(8, CUBE_F) @ CUBE, q[:8], atol=2e-3)
    assert np.allclose(cm.surface(CUBE, CUBE_F, steps=2)[0][:8], cm.limit_matrix(8, CUBE_F) @ CUBE)


def test_all_edges_sharp_is_the_box_itself():
    c = list(cm.edge_faces(CUBE_F))
    assert np.allclose(cm.limit_matrix(8, CUBE_F, c) @ CUBE, CUBE)


def test_sharp_ring_stays_in_its_plane():
    ring = [(1, 3), (3, 7), (5, 7), (1, 5)]                            # the four edges at z = 1
    p, _ = cm.surface(CUBE, CUBE_F, ring, 3)
    assert p[:, 2].max() == pytest.approx(1.0) and p[:, 2].min() > -1


def test_cage_through_puts_the_surface_on_the_places():
    want = CUBE * [2.0, 1.0, .5]
    cage = cm.cage_through(want, CUBE_F)
    assert np.allclose(cm.limit_matrix(8, CUBE_F) @ cage, want) and np.abs(cage).max() > 2


def test_open_border_and_fixed_points():
    p = np.array([[x, y, 0] for y in range(3) for x in range(3)], float)
    f = [[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6], [4, 5, 8, 7]]
    m = cm.limit_matrix(9, f) @ p
    assert np.allclose(m[4], p[4]) and np.allclose(m[[1, 3, 5, 7]], p[[1, 3, 5, 7]]) and m[0][0] > 0
    t = p.copy()
    t[4, 2] = 1
    cage = cm.cage_through(t, f, fixed={0: [0, 0, 0]})
    assert np.allclose(cage[0], 0, atol=1e-3) and cage[4, 2] > 1


@pytest.mark.parametrize("faces,said", [([[0, 1, 9]], "numbered"), ([[0, 1, 1]], "different"), ([[0, 1, 2]] * 3, "more than two"),
                                        ([[0, 1, 2]], "on no face")])
def test_bad_cages_are_named(faces, said):
    with pytest.raises(ValueError, match=said):
        cm.check(4, faces)


def test_half_sharp_edges_lie_between():
    ring = [(1, 3), (3, 7), (5, 7), (1, 5)]
    top = [cm.surface(CUBE, CUBE_F, {e: s for e in ring}, 4)[0][1, 2] for s in (0, 1, 2, cm.ALWAYS)]
    assert top == sorted(top) and top[0] < top[1] < top[2]
    m = cm.limit_matrix(8, CUBE_F, {e: 2 for e in ring}) @ CUBE
    assert np.allclose(m, cm.surface(CUBE, CUBE_F, {e: 2 for e in ring}, 4)[0][:8])


def follow(now, calls):
    p = np.array(now, float)
    for c in calls:
        i = c["points"]
        if c["kind"] == "move":
            p[i] += c["by"]
        else:
            ax, o = np.array(c["axes"]), np.array(c["centre"])
            p[i] = o + ((p[i] - o) @ ax.T * c["factors"]) @ ax
    return p


def test_plan_reaches_every_place_in_few_calls():
    r = np.random.default_rng(5)
    now = r.random((24, 3)) * 500
    to = now + r.normal(size=(24, 3)) * 30
    calls = cm.plan_moves(now, to)
    assert np.allclose(follow(now, calls), to, atol=1e-3) and len(calls) <= 14   # about two points per call
    assert len(cm.plan_moves(now, now * [1.2, .9, 1] + [0, 10, 0])) == 1          # one stretch
    assert cm.plan_moves(now, now + [5, 0, 0])[0]["kind"] == "move"
    assert cm.plan_moves(now, now) == []


def test_wrap_onto_a_ball():
    p, f, _ = cm.subdivide(CUBE * 60, CUBE_F)
    t, q = cm.surface(CUBE, CUBE_F, steps=4)
    ball = t / np.linalg.norm(t, axis=1)[:, None] * 100
    q = np.array(q)
    tris = np.concatenate([ball[q[:, [0, 1, 2]]], ball[q[:, [0, 2, 3]]]])
    cage, off = cm.wrap(p, f, {}, tris)
    assert off["largest"] < 1.0 and off["typical"] < .3
