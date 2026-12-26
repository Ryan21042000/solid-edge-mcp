"""Triangle meshes of sculpted pieces -> smooth patches. All meshes here are made by formula."""

from collections import defaultdict

import numpy as np
import pytest

from solid_edge_mcp.se import skin
from solid_edge_mcp.se.mesh_grid import skin_of


# ---- meshes ----------------------------------------------------------------------------------
def _triangles(v: np.ndarray, q: np.ndarray, seed: int = 1) -> np.ndarray:
    """Every cell cut along a random diagonal, in random order, rounded like a file with small numbers."""
    r = np.random.default_rng(seed)
    q = np.array([np.roll(a, r.integers(4)) for a in q])
    t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    t = np.array([np.roll(a, r.integers(3)) for a in t[r.permutation(len(t))]])
    return np.asarray(v, np.float32)[t].astype(float)


def _box(n: tuple[int, int, int], size: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """The skin of a block of n cells, as (corners, cells facing out)."""
    no, v, q = {}, [], []

    def at(p: tuple) -> int:
        if p not in no:
            no[p] = len(v)
            v.append([p[k] / n[k] * size[k] for k in range(3)])
        return no[p]
    for k in range(3):
        a, b = (k + 1) % 3, (k + 2) % 3
        for i in range(n[a]):
            for j in range(n[b]):
                for end in (0, n[k]):
                    cell = []
                    for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        p = [0, 0, 0]
                        p[k], p[a], p[b] = end, i + x, j + y
                        cell.append(at(tuple(p)))
                    q.append(cell if end else cell[::-1])
    return np.array(v, float), np.array(q)


def _subdivided(v: np.ndarray, q: np.ndarray, times: int) -> tuple[np.ndarray, np.ndarray]:
    """Catmull and Clark's rule, then every corner on the final surface (all corners closed)."""
    for level in range(times + 1):
        middle = v[q].mean(1)
        faces, around, number = defaultdict(list), defaultdict(set), np.bincount(q.ravel(), minlength=len(v))
        for k, c in enumerate(q.tolist()):
            for a, b in zip(c, c[1:] + c[:1]):
                faces[min(a, b), max(a, b)].append(k)
                around[a].add(b)
                around[b].add(a)
        f, e = np.zeros_like(v), np.zeros_like(v)
        for k in range(4):
            np.add.at(f, q[:, k], middle)
        for a, bs in around.items():
            e[a] = v[list(bs)].sum(0)
        n = number[:, None]
        if level == times:                                   # the place on the final surface
            diagonal = np.zeros_like(v)
            for k in range(4):
                np.add.at(diagonal, q[:, k], v[q[:, (k + 2) % 4]])
            return (n * n * v + 4 * e + diagonal) / (n * (n + 5)), q
        moved = (f / n + 2 * (v + e / n) / 2 + (n - 3) * v) / n
        edge = {ab: len(v) + len(q) + k for k, ab in enumerate(faces)}
        between = np.array([(v[a] + v[b] + middle[ks].sum(0)) / 4 for (a, b), ks in faces.items()])
        new = []
        for k, c in enumerate(q.tolist()):
            m = [edge[min(a, b), max(a, b)] for a, b in zip(c, c[1:] + c[:1])]
            new += [[c[i], m[i], len(v) + k, m[i - 1]] for i in range(4)]
        v, q = np.concatenate([moved, middle, between]), np.array(new)
    raise AssertionError


def _tube(rows: int, around: int, radius: float, length: float, bend: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(corners, cells, end triangles): a round bar along z, its flat ends cut into triangles from one corner of the outline."""
    a, z = np.arange(around) * 2 * np.pi / around, np.linspace(0, length, rows + 1)
    v = np.array([[radius * np.cos(x) + bend * np.sin(np.pi * h / length), radius * np.sin(x), h] for h in z for x in a])
    i, j = np.meshgrid(np.arange(around), np.arange(rows))
    p = lambda i, j: (j * around + i % around).ravel()                                                                 # noqa: E731
    q = np.stack([p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)], -1)
    top = rows * around
    ends = [[0, k + 1, k] for k in range(1, around - 1)] + [[top, top + k, top + k + 1] for k in range(1, around - 1)]
    return v, q, np.array(ends)


def _soft_cube(times: int = 2) -> tuple[np.ndarray, np.ndarray]:
    return _subdivided(*_box((2, 2, 2), (100.0, 80.0, 60.0)), times)


def _good(r: dict, off: float = 0.01) -> None:
    assert r["off"] < off
    assert r["gap"] < 1e-6
    assert r["folds"] == [] and skin.folds({"sides": r["surfaces"]}) is None
    for s in r["surfaces"]:
        assert max(s["nu"], s["nv"]) <= 240 and s["nu"] * s["nv"] <= 12000


# ---- tests -----------------------------------------------------------------------------------
def test_a_subdivided_block_becomes_six_smooth_patches():
    v, q = _soft_cube()
    r = skin_of(_triangles(v, q))
    _good(r)
    assert r["cells"] == len(q) and r["irregular"] == 8
    assert r["patches"] == 6 and not r["flats"]
    assert r["kink"] < 3
    fine = skin_of(_triangles(*_soft_cube(4)))["mesh_volume"]     # nearly the true surface
    assert r["volume"] == pytest.approx(fine, rel=2e-3)
    assert abs(r["volume"] - fine) < 0.3 * abs(r["mesh_volume"] - fine)


def test_the_order_and_the_diagonals_of_the_triangles_do_not_matter():
    v, q = _soft_cube()
    a, b = (skin_of(_triangles(v, q, seed)) for seed in (2, 3))
    assert a["patches"] == b["patches"] and a["volume"] == pytest.approx(b["volume"], rel=1e-6)


def test_a_mesh_that_faces_inward_is_turned():
    v, q = _soft_cube()
    r = skin_of(_triangles(v, q[:, ::-1]))
    assert r["volume"] > 0


def test_a_ring_is_cut_in_two_so_that_no_patch_is_closed_both_ways():
    n, m = 48, 16
    a, b = np.arange(n) * 2 * np.pi / n, np.arange(m) * 2 * np.pi / m
    v = np.array([[(60 + 15 * np.cos(y)) * np.cos(x), (60 + 15 * np.cos(y)) * np.sin(x), 15 * np.sin(y)] for x in a for y in b])
    q = np.array([[i * m + j, (i + 1) % n * m + j, (i + 1) % n * m + (j + 1) % m, i * m + (j + 1) % m] for i in range(n) for j in range(m)])
    r = skin_of(_triangles(v, q))
    _good(r)
    assert r["irregular"] == 0 and r["patches"] == 2
    assert r["volume"] == pytest.approx(2 * np.pi ** 2 * 60 * 15 ** 2, rel=2e-3)


def test_sharp_edges_stay_sharp():
    v, q = _box((8, 6, 4), (80.0, 60.0, 40.0))
    r = skin_of(_triangles(v, q))
    _good(r)
    assert r["patches"] == 6
    assert r["volume"] == pytest.approx(80 * 60 * 40, rel=1e-6)


def test_sharp_creases_in_a_soft_shape():
    """A ring with a lens for a section: two smooth sides that meet in two sharp edges."""
    n, m = 48, 8
    t = np.linspace(-1, 1, m + 1)
    lens = np.concatenate([np.stack([20 * t, -8 * (1 - t ** 2)], 1), np.stack([-20 * t, 8 * (1 - t ** 2)], 1)[1:-1]])
    a, k = np.arange(n) * 2 * np.pi / n, len(lens)
    v = np.array([[(70 + x) * np.cos(w), (70 + x) * np.sin(w), z] for w in a for x, z in lens])
    q = np.array([[i * k + j, (i + 1) % n * k + j, (i + 1) % n * k + (j + 1) % k, i * k + (j + 1) % k] for i in range(n) for j in range(k)])
    r = skin_of(_triangles(v, q))
    _good(r)
    assert r["patches"] == 2 and r["kink"] < 0.1
    assert r["volume"] == pytest.approx(2 * np.pi * 70 * 2 * 4 / 3 * 20 * 8, rel=2e-3)


def test_flat_ends_of_a_bent_bar_stay_open_and_are_listed():
    v, q, ends = _tube(20, 16, 12.0, 200.0, bend=25.0)
    mesh = np.concatenate([_triangles(v, q), np.asarray(v, np.float32)[ends].astype(float)])
    r = skin_of(mesh)
    _good(r)
    assert len(r["flats"]) == 2
    assert sorted(round(f["plane"]["normal"][2]) for f in r["flats"]) == [-1, 1]
    assert r["volume"] == pytest.approx(np.pi * 12 ** 2 * 200, rel=5e-3)


def test_a_long_patch_is_split_where_it_would_have_too_many_poles():
    v, q, ends = _tube(300, 8, 10.0, 1500.0)
    r = skin_of(np.concatenate([_triangles(v, q), v[ends]]))
    _good(r)
    assert r["patches"] >= 2


@pytest.mark.parametrize("spot", ["face", "corner"])
def test_a_torn_place_is_closed_again(spot: str):
    v, q = _soft_cube(3)
    whole = skin_of(_triangles(v, q))
    mid = v[np.bincount(q.ravel()) == 3][0] if spot == "corner" else v[np.argmin(np.linalg.norm(v - [50, 40, 60], axis=1))]
    near = (np.linalg.norm(v - mid, axis=1) < 9)[q].any(1)
    r = skin_of(_triangles(v, q[~near]))
    _good(r)
    assert any("damaged" in n for n in r["notes"])
    place, = r["filled"] or [None]
    if place:                                                # corners of the mesh that are not on the grid: none, or right there
        assert np.linalg.norm(np.array(place["center"]) - mid) < 12 and place["off"] < 0.1
    assert r["irregular"] == 8 and r["patches"] == whole["patches"]
    assert r["volume"] == pytest.approx(whole["volume"], rel=2e-3)


def _dented(v: np.ndarray, q: np.ndarray, mid: np.ndarray, size: float) -> np.ndarray:
    """The triangles with a round dent: the corners near `mid` go inward and are no longer where the grid had them."""
    v = v.copy()
    d = np.linalg.norm(v - mid, axis=1)
    near = d < size
    v[near] += (v.mean(0) - mid) / np.linalg.norm(v.mean(0) - mid) * 12 + np.random.default_rng(4).uniform(-1.5, 1.5, (near.sum(), 3))
    tris = _triangles(v, q[~near[q].all(1)])
    inner = v[q[near[q].all(1)]]                             # the bottom of the dent: triangles round the middle of every cell
    m = inner.mean(1)
    return np.concatenate([tris, *(np.stack([inner[:, k], inner[:, (k + 1) % 4], m], 1) for k in range(4))])


def test_a_dent_over_a_corner_of_the_design_is_filled_and_reported():
    v, q = _soft_cube(3)
    mid = v[np.bincount(q.ravel()) == 3][0]
    r = skin_of(_dented(v, q, mid, 12.0))
    _good(r, 0.02)
    assert r["filled"] and all(x["what"] == "cut" for x in r["filled"])
    assert np.linalg.norm(np.array(r["filled"][0]["center"]) - mid) < 20 and r["filled"][0]["off"] > 3
    assert r["volume"] == pytest.approx(skin_of(_triangles(v, q))["volume"], rel=0.02)


def test_a_hairline_groove_is_closed():
    """A flat bar with a V groove 0.3 mm wide that runs out in a point at both ends."""
    x = np.linspace(0, 200, 21)
    y = np.array([0, 15, 30, 45, 45, 45, 60, 75, 90.0])
    wide = 0.15 * np.sin(np.pi * x / 200)
    top = np.array([[[a, b + (j - 4) * w * (3 <= j <= 5), 30 + 6 * np.sin(np.pi * b / 90) - w * (j == 4)] for j, b in enumerate(y)]
                    for a, w in zip(x, wide)])
    n, m = len(x), len(y)
    ids = np.arange(n * m).reshape(n, m)
    ids[[0, -1], 4:6] = ids[[0, -1], 3:4]                    # the ends of the groove
    low = n * m + np.arange(n * m).reshape(n, m)
    low[:, 4:6] = low[:, 3:4]
    v = np.concatenate([top.reshape(-1, 3), top.reshape(-1, 3) * [1, 1, 0]])
    cells = lambda k: np.stack([k[:-1, :-1], k[1:, :-1], k[1:, 1:], k[:-1, 1:]], -1).reshape(-1, 4)                     # noqa: E731
    rim = lambda k: np.concatenate([k[:, 0], k[-1, 1:], k[-2::-1, -1], k[0, -2:0:-1]])                                 # noqa: E731
    wall = np.stack([rim(low), np.roll(rim(low), -1), np.roll(rim(ids), -1), rim(ids)], -1)
    q = np.concatenate([cells(ids), cells(low)[:, ::-1], wall])
    r = skin_of(_triangles(v, q))
    _good(r)
    assert [x["what"] for x in r["filled"]] == ["groove"]
    assert 0.05 < r["filled"][0]["off"] < 0.3 and r["patches"] == 6


def test_random_triangles_are_refused():
    r = np.random.default_rng(5)
    p = r.normal(size=(300, 3))
    p = 50 * p / np.linalg.norm(p, axis=1)[:, None]
    tris = []                                                # the convex hull, found the slow way: grow it point by point
    faces = [(0, 1, 2), (0, 2, 1)]
    for k in range(3, len(p)):
        n = {f: np.cross(p[f[1]] - p[f[0]], p[f[2]] - p[f[0]]) for f in faces}
        seen = [f for f in faces if n[f] @ (p[k] - p[f[0]]) > 0]
        edges = {(f[i], f[(i + 1) % 3]) for f in seen for i in range(3)}
        faces = [f for f in faces if f not in set(seen)] + [(a, b, k) for a, b in edges if (b, a) not in edges]
    tris = p[np.array(faces)]
    with pytest.raises(ValueError, match="grid|cells"):
        skin_of(tris)


def _seam() -> np.ndarray:
    """A soft block with a V seam round its middle, a few hundredths wide at the bottom: (cells, 4, 3)."""
    v, q = _soft_cube(3)
    v = v - (v.max(0) + v.min(0)) / 2
    row = np.abs(v[:, 0]) < 1e-3
    assert row.sum() > 8
    v[row, 1:] *= 0.86
    near = np.unique(q[row[q].any(1)])
    near = near[~row[near]]
    v[near, 0] *= 0.02
    return v[q]


def test_listed_cells_are_used_where_a_seam_looks_like_a_cut(monkeypatch):
    from solid_edge_mcp.se import mesh_grid as mg
    cells = _seam()
    tris = np.concatenate([cells[:, [0, 1, 2]], cells[:, [0, 2, 3]]])
    asked, real = [], mg._skin

    def skin(t, most, known):
        asked.append(known is not None)
        r = real(t, most, known)
        return r if known is not None else {**r, "filled": [{"what": "cut", "off": 25.0}]}
    monkeypatch.setattr(mg, "_skin", skin)
    r = mg.skin_of(tris, cells=cells)
    assert asked == [False, True] and r["filled"] == [] and r["off"] < 1e-6 and r["cells"] == len(cells)
    assert mg.skin_of(tris)["filled"][0]["what"] == "cut" and len(asked) == 3
    assert mg.skin_of(tris, cells=cells[1:])["filled"]        # an open list: the usual way stays


def test_listed_cells_that_face_inward_are_turned():
    from solid_edge_mcp.se import mesh_grid as mg
    v, q = _soft_cube()
    v = v - v.mean(0)
    out = mg._listed(v, v[q])
    assert (out == q).all() or (out == q[:, ::-1]).all()
    again = mg._listed(v, v[q[:, ::-1]])
    n = lambda c: np.cross(v[c[:, 1]] - v[c[:, 0]], v[c[:, 3]] - v[c[:, 0]])
    assert ((n(again) * v[again].mean(1)).sum(1) > 0).all() and ((n(out) * v[out].mean(1)).sum(1) > 0).all()
