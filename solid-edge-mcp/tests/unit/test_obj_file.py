"""Polygon files -> whole pieces -> smooth patches. All meshes here are made by formula and written as .obj text."""

import time
from pathlib import Path

import numpy as np
import pytest

from solid_edge_mcp.se import obj_file as obj
from solid_edge_mcp.se.mesh_grid import skin_of

Cells = list[list[int]]


# ---- meshes ----------------------------------------------------------------------------------
def _box(n: tuple[int, int, int], size: tuple[float, float, float]) -> tuple[np.ndarray, Cells]:
    """The skin of a block of n cells with x and y around 0 and z from 0 up, cells facing out."""
    no: dict[tuple, int] = {}
    v, q = [], []

    def at(p: list[int]) -> int:
        if tuple(p) not in no:
            no[tuple(p)] = len(v)
            v.append([(p[k] / n[k] - (0.5 if k < 2 else 0)) * size[k] for k in range(3)])
        return no[tuple(p)]
    for k in range(3):
        a, b = (k + 1) % 3, (k + 2) % 3
        for i in range(n[a]):
            for j in range(n[b]):
                for end in (0, n[k]):
                    cell = []
                    for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        p = [0, 0, 0]
                        p[k], p[a], p[b] = end, i + x, j + y
                        cell.append(at(p))
                    q.append(cell if end else cell[::-1])
    return np.array(v, float), q


def _text(v: np.ndarray, faces: Cells, name: str = "", first: int = 0, ends: str = "") -> str:
    lines = [f"o {name}"] if name else []
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in np.asarray(v).tolist()]
    return "\n".join(lines + ["f " + " ".join(f"{i + 1 + first}{ends}" for i in f) for f in faces]) + "\n"


def _file(folder: Path, text: str) -> Path:
    path = folder / "mesh.obj"
    path.write_text(text, encoding="utf-8")
    return path


def _read(folder: Path, v: np.ndarray, faces: Cells) -> obj.Piece:
    """Written, read back; the mesh is one piece."""
    piece, = obj.pieces(obj.read_obj(_file(folder, _text(v, faces, "seat"))))
    return piece


def _cushion(folder: Path, steps: int = 2) -> tuple[np.ndarray, Cells]:
    """A soft block, 400 x 400 x 100 before smoothing, as a designer exports it: smoothed cells."""
    s = obj.smoothed(_read(folder, *_box((4, 4, 2), (400.0, 400.0, 100.0))), steps)
    return s.points, s.polygons()


def _part(v: np.ndarray, faces: Cells, *axes: int) -> Cells:
    """Only the cells on the upper side of 0 along these axes."""
    return [f for f in faces if all(v[f][:, k].mean() > 0 for k in axes)]


def _smooth(piece: obj.Piece, off: float = 0.01) -> dict:
    r = skin_of(obj.triangles(piece))
    assert r["off"] < off and r["gap"] < 1e-6 and r["folds"] == []
    return r


# ---- reading ---------------------------------------------------------------------------------
@pytest.mark.parametrize("ends", ["", "/7", "//3", "/7/3"])
def test_all_ways_to_write_a_corner(tmp_path: Path, ends: str):
    v, q = _box((1, 1, 1), (2, 2, 2))
    m = obj.read_obj(_file(tmp_path, "# a comment\nmtllib a.mtl\nvn 0 0 1\nvt 0 0\n" + _text(v, q, "a b", ends=ends) + "l 1 2\n"))
    assert m.names[m.owner[0]] == "a b" and np.allclose(m.points, v)
    assert m.corners.reshape(-1, 4).tolist() == q


def test_corners_counted_backwards_long_lines_and_colours(tmp_path: Path):
    text = "v 0 0 0 1 0 0\nv 1 0 0 0 1 0\nv 1 1 0 0 0 1\nv 0 1 0 1 1 1\nf -4 -3 \\\n  -2 -1  # the first\nv 0 0 1\nf -1 1 2\n"
    m = obj.read_obj(_file(tmp_path, text))
    assert m.corners.tolist() == [0, 1, 2, 3, 4, 0, 1] and m.start.tolist() == [0, 4, 7]
    assert m.points.shape == (5, 3)


@pytest.mark.parametrize("text, words", [
    ("v 0 0 0\n", "no faces"), ("", "no faces"),
    ("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 4\n", "line 4: a face names a point"),
    ("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\n", "line 4: a face names a point"),
    ("v 0 0 0\nv 1 0 0\nv 0 1 0\nf -4 1 2\n", "line 4: a face names a point"),
    ("v 0 0 0\nv 1 0 0\nf 1 2\n", "line 3: a face needs three"),
    ("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 x\n", "line 4: a face is a list"),
    ("v 0 0 0\nv 1 nan 0\nv 0 1 0\nf 1 2 3\n", "point 2 .* not finite"),
    ("v 0 0 0\nv 1 inf 0\nv 0 1 0\nf 1 2 3\n", "point 2 .* not finite"),
    ("v 0 0 0\nv 1 0,5 0\nv 0 1 0\nf 1 2 3\n", "no number"),
    ("v 0 0\nf 1 1 1\n", "line 1: a point needs"),
    ("v 1 1 1\nf 1 1 1\n", "no face .* area")])
def test_bad_files_are_refused_in_plain_words(tmp_path: Path, text: str, words: str):
    with pytest.raises(ValueError, match=words):
        obj.pieces(obj.read_obj(_file(tmp_path, text)))


def test_files_that_are_too_large_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = _file(tmp_path, _text(*_box((2, 2, 2), (1, 1, 1))))
    monkeypatch.setattr(obj, "MOST_FACES", 20)
    with pytest.raises(ValueError, match="24 faces"):
        obj.read_obj(path)
    monkeypatch.setattr(obj, "MOST_MB", 0.0001)
    with pytest.raises(ValueError, match="MB"):
        obj.read_obj(path)


def test_a_large_file_takes_seconds(tmp_path: Path):
    n = 548                                                  # 300,304 cells
    x, y = (a.ravel() for a in np.meshgrid(np.arange(n + 1), np.arange(n + 1)))
    k = (np.arange(n)[:, None] * (n + 1) + np.arange(n)).ravel()
    path = _file(tmp_path, _text(np.stack([x, y, np.sin(x / 50)], 1), np.stack([k, k + 1, k + n + 2, k + n + 1], 1).tolist()))
    t = time.perf_counter()
    m = obj.read_obj(path)
    p, = obj.pieces(m)
    assert time.perf_counter() - t < 20 and p.faces == n * n and len(p.rims[0]) == 4 * n


# ---- pieces ----------------------------------------------------------------------------------
def test_two_pieces_in_one_file(tmp_path: Path):
    v, q = _box((2, 2, 2), (100, 80, 60))
    text = _text(v, q, "seat") + _text(v + [0, 0, 60], q, "back", len(v)) + _text(v + [500, 0, 0], q, "", 2 * len(v))
    found = obj.pieces(obj.read_obj(_file(tmp_path, text)))
    assert [p.name for p in found] == ["seat", "back 1", "back 2"]           # they touch, but objects never grow together
    assert all(p.closed and p.faces == p.quads == 24 for p in found)
    assert found[0].size == pytest.approx((100, 80, 60)) and found[0].state == "closed: a whole piece"


def test_closed_bodies_of_one_object_that_touch_stay_apart(tmp_path: Path):
    v, q = _box((2, 2, 2), (100, 80, 60))
    text = _text(np.concatenate([v, v + [100, 0, 0]]), q + [[i + len(v) for i in f] for f in q], "feet")
    found = obj.pieces(obj.read_obj(_file(tmp_path, text)))
    assert [p.name for p in found] == ["feet 1", "feet 2"] and all(p.closed for p in found)


def test_points_that_are_stored_once_per_face_are_joined(tmp_path: Path):
    v, q = _box((3, 2, 2), (100, 80, 60))
    r = np.random.default_rng(1)
    loose = v[np.array(q).ravel()] + r.uniform(-2e-4, 2e-4, (4 * len(q), 3))
    p = _read(tmp_path, loose, np.arange(4 * len(q)).reshape(-1, 4).tolist())
    assert p.closed and len(p.points) == len(v) and p.volume == pytest.approx(100 * 80 * 60, rel=1e-4)


def test_groups_may_be_parts_of_one_surface(tmp_path: Path):
    v, q = _box((2, 2, 2), (100, 80, 60))
    lines = _text(v, q).splitlines()
    lines.insert(len(v) + 5, "g wide part")
    lines.insert(len(v), "g small part")
    p, = obj.pieces(obj.read_obj(_file(tmp_path, "\n".join(lines))))
    assert p.closed and p.name == "wide part"


def test_faces_the_wrong_way_are_turned_and_told(tmp_path: Path):
    v, q = _box((2, 2, 2), (100, 80, 60))
    some = _read(tmp_path, v, [f[::-1] if i in (1, 2, 9) else f for i, f in enumerate(q)])
    assert some.flipped == 3 and "3 of 24 faces" in some.state and some.volume == pytest.approx(480000)
    every = _read(tmp_path, v, [f[::-1] for f in q])
    assert every.flipped == 24 and every.closed and every.volume == pytest.approx(480000)


def test_unclean_meshes_are_told(tmp_path: Path):
    v, q = _box((2, 2, 2), (100, 80, 60))
    twice = _read(tmp_path, v, q + [q[0]])
    assert twice.closed and twice.doubled == 1 and "there twice" in twice.state
    line = [i for i, p in enumerate(v) if p[0] == 0 and p[1] != 0 or p[0] == 0 and p[2] in (0, 60)]      # round the middle, x = 0
    line.sort(key=lambda i: np.arctan2(v[i][2] - 30, v[i][1]))
    inner = _read(tmp_path, v, q + [line])
    assert inner.crowded == 8 and not inner.closed and "8 edges" in inner.state
    n = 12                                                   # a band with half a twist
    a = np.arange(n) * 2 * np.pi / n
    band = np.array([[(50 + s * np.cos(x / 2)) * np.cos(x), (50 + s * np.cos(x / 2)) * np.sin(x), s * np.sin(x / 2)]
                     for x in a for s in (-9, 9)])
    cells = [[2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2] for i in range(n - 1)] + [[2 * n - 2, 2 * n - 1, 0, 1]]
    p = _read(tmp_path, band, cells)
    assert p.one_sided and not p.closed and "twisted" in p.state


# ---- halves and quarters ---------------------------------------------------------------------
@pytest.mark.parametrize("axes, kind", [((0,), "half"), ((1,), "half"), ((0, 1), "quarter")])
def test_part_of_a_cushion_becomes_the_whole_one(tmp_path: Path, axes: tuple, kind: str):
    v, q = _cushion(tmp_path)
    whole, part = _read(tmp_path, v, q), _read(tmp_path, v, _part(v, q, *axes))
    found = obj.mirror_planes(part)
    assert found["kind"] == kind and not found["ambiguous"]
    assert sorted((x["axis"], x["at"]) for x in found["planes"]) == [("xyz"[k], 0.0) for k in axes]
    assert part.state.startswith(f"{kind} of a piece: mirror it at") and not part.closed
    p = obj.mirrored(part, found["planes"])
    assert p.closed and p.faces == whole.faces == p.quads and len(p.points) == len(whole.points)
    assert p.size == pytest.approx(whole.size) and p.volume == pytest.approx(whole.volume, rel=1e-6)
    a, b = _smooth(whole), _smooth(p)
    assert b["patches"] == a["patches"] == 6 and b["irregular"] == 8
    assert b["volume"] == pytest.approx(a["volume"], rel=1e-5) and b["volume"] == pytest.approx(p.volume, rel=0.01)


def test_the_seam_is_put_exactly_on_the_plane(tmp_path: Path):
    v, q = _cushion(tmp_path)
    r = np.random.default_rng(2)
    v = v.copy()
    v[np.abs(v[:, 0]) < 1e-9, 0] = r.uniform(-0.1, 0.1, (np.abs(v[:, 0]) < 1e-9).sum())
    part = _read(tmp_path, v, _part(v, q, 0))
    p = obj.mirrored(part, obj.mirror_planes(part)["planes"])
    assert p.closed and (p.points[:, 0] == 0).sum() == len(part.rims[0])


def test_a_shell_open_underneath_is_no_sure_half(tmp_path: Path):
    v, q = _cushion(tmp_path)
    shell = _read(tmp_path, v - [0, 0, 50], [f for f in q if v[f][:, 2].mean() > 50])
    found = obj.mirror_planes(shell)
    assert found["ambiguous"] and [x["axis"] for x in found["planes"]] == ["z"] and not found["planes"][0]["sure"]
    assert "open underneath" in shell.state and "mirror it" not in shell.state
    with pytest.raises(ValueError, match="closed"):          # skin_of takes no open shell either
        skin_of(obj.triangles(shell))
    turned = obj.mirror_planes(_read(tmp_path, v[:, [0, 2, 1]] * [1, 1, -1] - [0, 50, 0], [f for f in q if v[f][:, 2].mean() > 50]), up="y")
    assert turned["ambiguous"] and turned["planes"][0]["axis"] == "y" and "open underneath" in turned["why"]


def test_half_a_shell_open_underneath_asks_but_knows_the_upright_plane(tmp_path: Path):
    v, q = _cushion(tmp_path)
    v = v - [0, 0, 50]
    part = _read(tmp_path, v, [f for f in _part(v, q, 0) if v[f][:, 2].mean() > 0])
    found = obj.mirror_planes(part)
    sure = [x for x in found["planes"] if x["sure"]]
    assert found["ambiguous"] and [x["axis"] for x in sure] == ["x"]
    p = obj.mirrored(part, sure)
    assert len(p.rims) == 1 and "open underneath" in p.state and p.size[0] == pytest.approx(np.ptp(v[:, 0]))


def test_a_cap_cut_off_a_dome_is_not_square(tmp_path: Path):
    """The side of a ball beyond x = 0, less than half of it."""
    a, b = np.linspace(0.05, np.radians(55), 9), np.arange(24) * 2 * np.pi / 24
    v = 100 * np.array([[np.cos(x) - np.cos(np.radians(55)), np.sin(x) * np.cos(y), np.sin(x) * np.sin(y)] for x in a for y in b])
    cells = [[i * 24 + j, (i + 1) * 24 + j, (i + 1) * 24 + (j + 1) % 24, i * 24 + (j + 1) % 24] for i in range(8) for j in range(24)]
    found = obj.mirror_planes(_read(tmp_path, v, cells + [list(range(24))]))
    assert found["ambiguous"] and "off square" in found["why"] and 25 < found["planes"][0]["angle"] < 45


def test_open_ends_and_sheets_are_no_sure_halves(tmp_path: Path):
    v, q = _box((6, 2, 2), (300, 40, 40))
    tube = _read(tmp_path, v + [150, 0, 0], [f for f in q if np.ptp(v[f][:, 0]) > 1])         # both ends open, one of them at 0
    found = obj.mirror_planes(tube)
    assert found["ambiguous"] and len(found["planes"]) == 2 and found["kind"] is None
    x, y = (a.ravel() for a in np.meshgrid(np.arange(6.0), np.arange(6.0)))
    sheet = _read(tmp_path, np.stack([80 * x, 80 * y - 200, 3 * x * x], 1),
                  [[6 * j + i, 6 * j + i + 1, 6 * j + i + 7, 6 * j + i + 6] for i in range(5) for j in range(5)])
    assert obj.mirror_planes(sheet)["ambiguous"] and not any(x["sure"] for x in obj.mirror_planes(sheet)["planes"])
    v, q = _cushion(tmp_path)
    away = obj.mirror_planes(_read(tmp_path, v + [700, 0, 0], _part(v, q, 0)))
    assert away["ambiguous"] and away["kind"] == "half" and away["planes"][0]["at"] == pytest.approx(700) and "not at 0" in away["why"]


def test_a_hole_in_a_flat_side_is_no_plane(tmp_path: Path):
    v, q = _box((4, 4, 2), (200, 200, 100))
    p = _read(tmp_path, v, [f for f in q if not (v[f][:, 2].max() == 0 and np.abs(v[f][:, :2].mean(0)).max() < 30)])
    found = obj.mirror_planes(p)
    assert found == {"planes": [], "kind": None, "ambiguous": False, "rounded": 0.0, "why": "open: 1 opening, not in a mirror plane"}


def test_a_quarter_with_a_corner_rounded_by_the_subdivision(tmp_path: Path):
    """An open edge is smoothed as a curve of its own: where two planes cross it cuts the corner, one sixth of a cage cell deep."""
    v, q = _cushion(tmp_path)
    whole, part = _read(tmp_path, v, q), _part(v, q, 0, 1)
    v = v.copy()
    v[:, :2] += (90 / 6 * (1 - v[:, :2].sum(1) / 90).clip(0, 1) ** 3 * (v[:, :2] > -1e-6).all(1))[:, None]
    p = _read(tmp_path, v, part)
    found = obj.mirror_planes(p)
    assert found["ambiguous"] and found["kind"] == "quarter" and found["rounded"] == pytest.approx(15 * 2 ** 0.5, abs=0.1)
    assert "rounded by the subdivision" in p.state and "with the mirror on" in p.state
    full = obj.mirrored(p, found["planes"])
    assert full.closed and full.faces == len(q) and full.moved == found["rounded"] and "pulled straight, by up to 21.2" in full.state
    assert obj.placed(full, factor=2.0).moved == pytest.approx(2 * full.moved)
    r = _smooth(full)
    assert r["patches"] == 6 and r["volume"] == pytest.approx(whole.volume, rel=0.02)


def test_a_quarter_of_a_piece_with_a_hole_in_the_middle_is_no_rounded_corner(tmp_path: Path):
    v, q = _cushion(tmp_path, 3)
    p = _read(tmp_path, v, [f for f in _part(v, q, 0, 1) if np.linalg.norm(v[f][:, :2].mean(0)) > 60])
    found = obj.mirror_planes(p)
    assert found["ambiguous"] and found["rounded"] == 0 and "goes on outside" in found["why"]
    whole = obj.mirrored(p, found["planes"])                 # when the caller insists: the hole stays, top and bottom
    assert whole.moved == 0 and len(whole.rims) == 2


def test_a_half_with_a_wall_in_the_middle_loses_the_wall(tmp_path: Path):
    v, q = _box((2, 2, 2), (100, 80, 60))
    half = _read(tmp_path, v + [50, 0, 0], q)
    p = obj.mirrored(half, [{"axis": "x", "at": 0.0}])
    assert p.closed and p.volume == pytest.approx(2 * 480000) and p.faces == 2 * (24 - 4)


def test_mirroring_in_the_wrong_place_is_refused(tmp_path: Path):
    v, q = _cushion(tmp_path)
    p = _read(tmp_path, v, _part(v, q, 0))
    with pytest.raises(ValueError, match="both sides"):
        obj.mirrored(p, [{"axis": "y", "at": 0.0}])
    with pytest.raises(ValueError, match="no open edge"):
        obj.mirrored(p, [{"axis": "x", "at": -20.0}])


# ---- place and size --------------------------------------------------------------------------
def test_placed_turns_scales_and_moves(tmp_path: Path):
    v, q = _box((2, 2, 2), (0.5, 0.4, 0.3))
    m = obj.read_obj(_file(tmp_path, _text(np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1) + [1, 2, 3], q, "seat")))        # y up, metres
    p, = obj.pieces(obj.placed(m, "y", 1000.0))
    assert p.size == pytest.approx((500, 400, 300)) and p.flipped == 0 and p.points.min(0) == pytest.approx([750, -3200, 2000])
    low = obj.placed(m, "y", 1000.0, "bottom_center")
    assert low.points == pytest.approx(v * 1000)
    two = obj.placed([p, obj.placed(p, factor=1.0)], origin="bottom_center")
    assert len(two) == 2 and two[0].points == pytest.approx(v * 1000) and two[0].closed
    for bad in ({"up": "x"}, {"factor": 0}, {"factor": float("nan")}, {"origin": "middle"}):
        with pytest.raises(ValueError):
            obj.placed(m, **bad)


def test_units_are_a_hint():
    assert [x["unit"] for x in obj.guess_units((0.6, 0.6, 0.9))] == ["m"]
    assert [x["unit"] for x in obj.guess_units((600, 550, 900))] == ["mm"]
    assert [x["unit"] for x in obj.guess_units(24)] == ["in", "cm"]
    assert obj.guess_units(5000) == []


# ---- triangles -------------------------------------------------------------------------------
def test_polygons_with_dents_and_straight_corners_are_cut_right(tmp_path: Path):
    outline = np.array([[0, 0], [50, 0], [100, 0], [100, 60], [60, 60], [60, 30], [40, 30], [40, 60], [0, 60]], float)     # a U
    n = len(outline)
    v = np.concatenate([np.c_[outline, np.zeros(n)], np.c_[outline, np.full(n, 20.0)]])
    p = _read(tmp_path, v, [list(range(n))[::-1], list(range(n, 2 * n))] + [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)])
    t = obj.triangles(p)
    normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    assert len(t) == 2 * (n - 2) + 2 * n and np.linalg.norm(normal, axis=1).min() > 1
    top = normal[(t[:, :, 2] == 20).all(1)]
    assert (top[:, 2] > 0).all() and top[:, 2].sum() / 2 == pytest.approx(100 * 60 - 20 * 30)


def test_a_dented_cell_is_cut_inside(tmp_path: Path):
    v = np.array([[0, 0, 0], [100, 0, 0], [20, 20, 0], [0, 100, 0], [30, 30, 90]], float)
    p = _read(tmp_path, v, [[1, 2, 3, 0], [0, 4, 1], [1, 4, 2], [2, 4, 3], [3, 4, 0]])
    t = obj.triangles(p)
    flat = t[(t[:, :, 2] == 0).all(1)]
    area = np.cross(flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0])[:, 2]
    assert len(flat) == 2 and len(set(np.sign(area))) == 1 and abs(area.sum()) / 2 == pytest.approx(2000)


# ---- cages -----------------------------------------------------------------------------------
def test_a_cube_cage_becomes_a_smooth_body(tmp_path: Path):
    cube = _read(tmp_path, *_box((1, 1, 1), (100, 100, 100)))
    c = obj.coarse_or_dense(cube)
    assert c["kind"] == "cage" and not c["sure"] and "plain block" in c["why"]
    p = obj.smoothed(cube, 4)
    assert p.closed and p.faces == 6 * 4 ** 4 and obj.coarse_or_dense(p)["kind"] == "dense"
    r = _smooth(p)
    fine = obj.smoothed(cube, 6).volume
    assert r["patches"] == 6 and r["volume"] == pytest.approx(fine, rel=2e-3)


def test_coarse_and_dense_are_told_apart(tmp_path: Path):
    v, q = _box((8, 6, 2), (500, 500, 100))
    v[:, 2] += (v[:, 2] > 60) * 30 * np.cos(np.pi * v[:, 0] / 500) * np.cos(np.pi * v[:, 1] / 500)
    cage = _read(tmp_path, v, q)
    assert obj.coarse_or_dense(cage)["kind"] == "cage" and obj.coarse_or_dense(cage)["sure"]
    for steps in (2, 3):
        c = obj.coarse_or_dense(obj.smoothed(cage, steps))
        assert c["kind"] == "dense" and c["sure"], c


@pytest.mark.parametrize("cut", [False, True])
def test_a_round_bar_with_flat_ends_is_no_cage(tmp_path: Path, cut: bool):
    n = 48
    a = np.arange(n) * 2 * np.pi / n
    v = np.array([[12 * np.cos(x), 12 * np.sin(x), z] for z in (0, 400) for x in a])
    p = _read(tmp_path, v, [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)] + [list(range(n))[::-1], list(range(n, 2 * n))])
    if cut:
        t = obj.triangles(p)
        p = _read(tmp_path, t.reshape(-1, 3), np.arange(3 * len(t)).reshape(-1, 3).tolist())
    c = obj.coarse_or_dense(p)
    assert p.closed and c["kind"] == "sharp" and not c["sure"] and "48 corners" in c["why"]


def test_half_a_cage_is_mirrored_before_it_is_smoothed(tmp_path: Path):
    v, q = _box((4, 4, 2), (400, 400, 100))
    half = _read(tmp_path, v, _part(v, q, 0))
    whole = obj.smoothed(obj.mirrored(half, obj.mirror_planes(half)["planes"]), 2)
    assert whole.closed and whole.volume == pytest.approx(obj.smoothed(_read(tmp_path, v, q), 2).volume, rel=1e-9)
    assert _smooth(whole)["patches"] == 6
    alone = obj.smoothed(half, 2)
    assert not alone.closed and obj.mirror_planes(alone)["planes"][0]["axis"] == "x"
    with pytest.raises(ValueError, match="fewer steps"):
        obj.smoothed(half, 6)


def test_a_cage_with_triangles_gives_four_sided_cells_only(tmp_path: Path):
    v = np.array([[0, 0, 0], [400, 0, 0], [400, 300, 0], [0, 300, 0], [0, 0, 150], [400, 0, 150]], float)              # a wedge
    p = obj.smoothed(_read(tmp_path, v, [[0, 3, 2, 1], [0, 1, 5, 4], [3, 4, 5, 2], [0, 4, 3], [1, 2, 5]]), 3)
    r = _smooth(p)
    assert p.quads == p.faces == 288 and r["patches"] == 10 and r["volume"] == pytest.approx(p.volume, rel=0.03)


# ---- to the smooth patches -------------------------------------------------------------------
def test_a_mesh_of_triangles_goes_the_same_way(tmp_path: Path):
    v, q = _cushion(tmp_path)
    r = np.random.default_rng(3)
    cut = [np.roll(f, r.integers(4)).tolist() for f in q]
    p = _read(tmp_path, v, [f[:3] for f in cut] + [[f[0], f[2], f[3]] for f in cut])
    assert p.closed and p.quads == 0 and p.faces == 2 * len(q)
    assert _smooth(p)["cells"] == len(q)


def test_a_file_in_metres_with_y_up_and_two_halves(tmp_path: Path):
    """The whole way in one go: two half cushions in one file, y up, metres."""
    v, q = _cushion(tmp_path)
    half = _part(v, q, 0)
    turned = lambda p: np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1) / 1000                                                # noqa: E731
    text = _text(turned(v), half, "seat") + _text(turned(v + [0, 0, 150]), half, "top", len(v))
    mesh = obj.read_obj(_file(tmp_path, text))
    assert obj.guess_units(np.ptp(mesh.points, axis=0))[0]["unit"] == "m"
    whole = [obj.mirrored(p, obj.mirror_planes(p)["planes"]) for p in obj.pieces(obj.placed(mesh, "y", 1000.0))]
    whole = obj.placed(whole, origin="bottom_center")
    assert [p.name for p in whole] == ["seat", "top"] and all(p.closed for p in whole)
    assert whole[0].points[:, 2].min() == pytest.approx(0) and whole[1].points[:, 2].min() == pytest.approx(150, abs=0.01)
    a, b = (_smooth(p) for p in whole)
    assert a["patches"] == b["patches"] == 6 and a["volume"] == pytest.approx(b["volume"], rel=1e-4)


# ---- the grid inside a mesh that was smoothed ---------------------------------------------------
def test_coarser_finds_the_modelled_grid_again(tmp_path):
    v, q = _box((4, 4, 2), (400.0, 400.0, 100.0))
    cage = _read(tmp_path, v, q)
    fine = obj.smoothed(cage, 3)
    faces = [fine.faces]
    while (less := obj.coarser(fine)) is not None:
        assert less.closed and less.volume > 0 and set(map(tuple, less.points)) <= set(map(tuple, fine.points))
        fine = less
        faces.append(fine.faces)
    assert faces[:4] == [4096, 1024, 256, 64]


def test_coarser_leaves_other_meshes_alone(tmp_path):
    odd = _read(tmp_path, *_box((3, 5, 1), (300.0, 500.0, 100.0)))          # an odd number of rows was not made by halving
    assert obj.coarser(odd) is None
    v, q = _box((4, 4, 2), (400.0, 400.0, 100.0))
    assert obj.coarser(_read(tmp_path, v, q[1:])) is None                   # open
    assert obj.coarser(_read(tmp_path, v, q[1:] + [q[0][:3], [q[0][0], q[0][2], q[0][3]]])) is None


def test_coarser_on_a_ring_without_odd_corners(tmp_path):
    n, k = 16, 8
    a, b = np.meshgrid(np.arange(n) * 2 * np.pi / n, np.arange(k) * 2 * np.pi / k, indexing="ij")
    v = np.stack([(200 + 50 * np.cos(b)) * np.cos(a), (200 + 50 * np.cos(b)) * np.sin(a), 50 * np.sin(b)], -1).reshape(-1, 3)
    q = [[i * k + j, (i + 1) % n * k + j, (i + 1) % n * k + (j + 1) % k, i * k + (j + 1) % k] for i in range(n) for j in range(k)]
    less = obj.coarser(_read(tmp_path, v, q))
    assert less.faces == n * k // 4 and less.closed
