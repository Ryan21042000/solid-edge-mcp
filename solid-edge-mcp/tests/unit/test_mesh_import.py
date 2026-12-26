"""import_mesh: what is decided for every piece of an .obj file, and what the tool answers (Solid Edge replaced by stand-ins)."""
import asyncio
import types

import numpy as np
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from solid_edge_mcp.se import mesh_import as mi
from solid_edge_mcp.se import obj_file as of
from solid_edge_mcp.se.mesh_grid import skin_of
from solid_edge_mcp.tools import mesh_file
from test_obj_file import _box, _text


def _write(folder, *parts):
    """parts: (name, points, faces) in mm with z up."""
    text, n = "", 0
    for name, v, q in parts:
        text += _text(v, q, name, n)
        n += len(v)
    path = folder / "model.obj"
    path.write_text(text, encoding="utf-8")
    return str(path)


def _plans(path, mirror=None, smooth=None, **k):
    return mi.read_plans(path, k.get("unit", "mm"), k.get("up", "z"), mirror, smooth, k.get("origin", "keep"))["plans"]


def _at(v, *to):
    return np.asarray(v) + np.array(to, float)


def _half(n=(4, 4, 2), size=(400.0, 400.0, 100.0), wall=False):
    """The x > 0 side of a block that is 2 x size[0] wide; wall: closed at x = 0."""
    v, q = _box(n, size)
    v = _at(v, size[0] / 2, 0, 0)
    if not wall:
        q = [f for f in q if max(v[i][0] for i in f) > 1e-6]
    return v, q


def _span(plan, k=0):
    p = plan.piece.points[plan.piece.corners]
    return round(float(p[:, k].min()), 1), round(float(p[:, k].max()), 1)


# ---- file and unit ----------------------------------------------------------------------------
def test_other_files_and_missing_ones_are_refused(tmp_path):
    with pytest.raises(ValueError, match="open_3d_file"):
        mi.check_path(str(tmp_path / "a.stl"))
    with pytest.raises(ValueError, match="no such file"):
        mi.check_path(str(tmp_path / "a.obj"))


def test_a_unit_is_only_guessed_when_one_fits():
    assert mi.factor_of([0.56, 0.6, 0.9], None) == ("m", 1000.0, True)
    assert mi.factor_of([0.56, 0.6, 0.9], "in") == ("in", 25.4, False)
    with pytest.raises(ValueError, match="give file_units"):
        mi.factor_of([30.0, 30.0, 35.0], None)
    with pytest.raises(ValueError, match="one of"):
        mi.factor_of([1.0, 1.0, 1.0], "yard")


# ---- pieces -----------------------------------------------------------------------------------
def test_a_certain_half_becomes_whole_and_a_cage_is_smoothed(tmp_path):
    plan, = _plans(_write(tmp_path, ("SEAT", *_half())))
    assert plan.piece.closed and plan.question is None
    assert plan.did[0] == "mirrored at x = 0 mm"
    lo, hi = _span(plan)
    assert lo == -hi


def test_plain_boxes_are_never_smoothed_nor_asked_about(tmp_path):
    plan, = _plans(_write(tmp_path, ("LEG", *_box((1, 1, 1), (40.0, 40.0, 400.0)))))
    assert (plan.did, plan.question, plan.piece.faces) == ([], None, 6)


def test_smooth_true_and_false_decide(tmp_path):
    path = _write(tmp_path, ("PAD", *_box((4, 4, 2), (400.0, 400.0, 100.0))))
    assert _plans(path, smooth=False)[0].piece.faces == 64
    assert _plans(path, smooth=True)[0].piece.faces == 64 * 16


def test_a_cage_with_triangles_and_a_six_sided_face_still_gives_clean_surfaces(tmp_path):
    v, q = _box((4, 4, 2), (400.0, 400.0, 100.0))
    top = [f for f in q if min(v[i][2] for i in f) > 99]
    cut, a = top[0], top[5]
    b = next(f for f in top if len(set(a) & set(f)) == 2)
    while {a[0], a[-1]} != set(a) & set(b):                  # the shared edge closes a, then b
        a = a[1:] + a[:1]
    while {b[0], b[-1]} != set(a) & set(b):
        b = b[1:] + b[:1]
    q = [f for f in q if not any(set(f) == set(x) for x in (cut, a, b))] + [cut[:3], [cut[0], cut[2], cut[3]], a + b[1:-1]]
    plan, = _plans(_write(tmp_path, ("PAD", v, q)), smooth=True)
    assert plan.piece.closed and (np.diff(plan.piece.start) == 4).all()
    skin = skin_of(of.triangles(plan.piece))
    assert not skin["folds"] and skin["gap"] < 1e-3 and skin["off"] < 1e-3


def test_an_open_pad_is_a_question_until_the_user_says_take_it(tmp_path):
    v, q = _box((4, 4, 2), (400.0, 400.0, 100.0))
    q = [f for f in q if max(v[i][2] for i in f) > 1e-6]
    path = _write(tmp_path, ("PAD", v, q))
    assert 'mirror=["x"]' in _plans(path)[0].question                      # open at z = 0: the lower half may be missing
    assert _plans(path, mirror=[])[0].question is None
    assert "flat end" in _plans(_write(tmp_path, ("PAD", _at(v, 0, 0, 300), q)))[0].question


def test_an_opening_that_is_not_flat_never_goes_on(tmp_path):
    v, q = _box((4, 4, 1), (400.0, 400.0, 100.0))
    v = v.copy()
    v[:, 2] += 60 * np.cos(v[:, 0] / 90) * np.cos(v[:, 1] / 70)          # wavy, so that the rim is no plane
    top = [f for f in q if all(abs(v[i][2] - 100 - 60 * np.cos(v[i][0] / 90) * np.cos(v[i][1] / 70)) < 1e-6 for i in f)]
    path = _write(tmp_path, ("SHEET", v, top))
    assert all("no solid can be made" in _plans(path, mirror=m)[0].question for m in (None, []))


# ---- mirror = the user's word for the whole model -----------------------------------------------
def test_a_half_closed_at_the_middle_becomes_one_body(tmp_path):
    path = _write(tmp_path, ("FRAME", *_half(wall=True)))
    assert _span(_plans(path)[0]) == (0.0, 400.0)
    plan, = _plans(path, mirror=["x"], smooth=False)
    assert _span(plan) == (-400.0, 400.0) and plan.piece.closed
    assert plan.piece.volume == pytest.approx(2 * 400 * 400 * 100)


def test_two_closed_halves_that_touch_are_hinted_at_and_joined(tmp_path):
    v, q = _half(wall=True)
    path = _write(tmp_path, ("A", v, q), ("B", v * [-1, 1, 1], [f[::-1] for f in q]))
    plans = _plans(path)
    assert len(plans) == 2 and all('mirror=["x"]' in x.hint for x in plans)
    plan, = _plans(path, mirror=["x"], smooth=False)
    assert _span(plan) == (-400.0, 400.0) and plan.piece.volume == pytest.approx(2 * 400 * 400 * 100)


def test_a_leg_on_one_side_gets_a_mirrored_copy(tmp_path):
    v, q = _box((1, 1, 1), (40.0, 40.0, 400.0))
    path = _write(tmp_path, ("LEG", _at(v, 200, 0, 0), q), ("RAIL", *_box((1, 1, 1), (300.0, 20.0, 60.0))))
    plans = _plans(path, mirror=["x"])
    assert [(x.piece.name, _span(x)) for x in plans] == [("LEG", (180.0, 220.0)), ("LEG MIRRORED X", (-220.0, -180.0)), ("RAIL", (-150.0, 150.0))]
    assert plans[1].piece.volume == pytest.approx(plans[0].piece.volume)      # still inside out the right way


def test_four_legs_from_one(tmp_path):
    v, q = _box((1, 1, 1), (40.0, 40.0, 400.0))
    plans = _plans(_write(tmp_path, ("LEG", _at(v, 200, 150, 0), q)), mirror=["x", "y"])
    assert sorted((_span(x)[0], _span(x, 1)[0]) for x in plans) == [(-220.0, -170.0), (-220.0, 130.0), (180.0, -170.0), (180.0, 130.0)]
    assert {x.piece.name for x in plans} == {"LEG", "LEG MIRRORED X", "LEG MIRRORED Y", "LEG MIRRORED X Y"}


def test_no_copy_where_a_piece_already_stands(tmp_path):
    v, q = _box((1, 1, 1), (40.0, 40.0, 400.0))
    w = _box((1, 1, 1), (44.0, 41.0, 400.0))[0]
    same = _plans(_write(tmp_path, ("L", _at(v, 200, 0, 0), q), ("R", _at(v, -200, 0, 0), q)), mirror=["x"])
    assert len(same) == 2
    other = _plans(_write(tmp_path, ("L", _at(v, 200, 0, 0), q), ("R", _at(w, -200, 0, 0), q)), mirror=["x"])
    assert len(other) == 2 and "R stands there" in other[0].did[0]


def test_bottom_center_moves_all_pieces_together(tmp_path):
    v, q = _box((1, 1, 1), (40.0, 40.0, 400.0))
    a, b = _plans(_write(tmp_path, ("A", _at(v, 100, 0, 50), q), ("B", _at(v, 300, 0, 50), q)), origin="bottom_center")
    assert (_span(a), _span(b), _span(a, 2)) == ((-120.0, -80.0), (80.0, 120.0), (0.0, 400.0))


def test_wrong_axis_name_or_piece(tmp_path):
    path = _write(tmp_path, ("LEG", *_box((1, 1, 1), (40.0, 40.0, 400.0))))
    with pytest.raises(ValueError, match="list of axes"):
        _plans(path, mirror=["left"])
    plans = _plans(path)
    with pytest.raises(ValueError, match="no piece named"):
        mi.chosen(plans, ["ARM"], None)
    with pytest.raises(ValueError, match="one per piece"):
        mi.chosen(plans, None, ["A", "B"])
    assert mi.chosen(plans, ["leg"], ["FRONT LEG"])[0][1] == "FRONT LEG"


# ---- the tool --------------------------------------------------------------------------------
@pytest.fixture
def built(monkeypatch):
    got = []

    async def run(job, *a, **k):
        return job(None)

    async def from_mesh(document, mesh, name, f, args, both, finer=(), whole=None, cells=()):
        got.append((name, len(mesh)))
        return {"body": name, "result": "rebuilt", "as": "stand-in"}
    monkeypatch.setattr(mesh_file, "_run", run)
    monkeypatch.setattr(mesh_file, "_scratch_doc", lambda app, name: types.SimpleNamespace(FullName=name))
    monkeypatch.setattr(mesh_file.shape_copy, "free_name", lambda d, name: name)
    monkeypatch.setattr(mesh_file, "_from_mesh", from_mesh)
    return got


def _two(tmp_path):
    v, q = _box((4, 4, 2), (400.0, 400.0, 100.0))
    return _write(tmp_path, ("LEG", _at(_box((1, 1, 1), (40.0, 40.0, 400.0))[0], 500, 0, 0), _box((1, 1, 1), (1.0, 1.0, 1.0))[1]),
                  ("PAD", v, [f for f in q if max(v[i][2] for i in f) > 1e-6]))


def test_without_a_part_it_only_lists(built, tmp_path):
    r = asyncio.run(mesh_file.import_mesh(_two(tmp_path), file_units="mm", up="z", units="in"))
    assert [x["piece"] for x in r["pieces"]] == ["LEG", "PAD"] and not built
    assert r["pieces"][0]["size"] == [1.575, 1.575, 15.748] and "question" in r["pieces"][1]


def test_pieces_with_a_question_are_not_built(built, tmp_path):
    r = asyncio.run(mesh_file.import_mesh(_two(tmp_path), "PART", file_units="mm", up="z"))
    assert (r["made"], r["of"], built) == (1, 2, [("LEG", 12)])
    assert r["bodies"][1]["result"] == "question"


def test_what_the_time_limit_leaves_is_named(built, tmp_path, monkeypatch):
    monkeypatch.setattr(mesh_file, "TIME_LIMIT", -1.0)
    r = asyncio.run(mesh_file.import_mesh(_two(tmp_path), "PART", file_units="mm", up="z"))
    assert (len(built), r["not_done_yet"]) == (1, ["PAD"])


def test_a_bad_file_is_a_plain_error(built, tmp_path):
    with pytest.raises(ToolError, match="no such file"):
        asyncio.run(mesh_file.import_mesh(str(tmp_path / "none.obj")))


def test_only_far_too_fine_meshes_are_built_from_a_coarser_grid(tmp_path, monkeypatch):
    fine = of.smoothed(_plans(_write(tmp_path, ("PAD", *_box((4, 4, 2), (400.0, 400.0, 100.0)))), smooth=False)[0].piece, 3)
    assert mi.levels(fine) == [fine]
    monkeypatch.setattr(mi, "ENOUGH", 1000)
    assert [x.faces for x in mi.levels(fine)] == [256, 1024, 4096]
    monkeypatch.setattr(mi, "MOST_CELLS", 500)
    assert [x.faces for x in mi.levels(fine)] == [256]


def test_reader_and_planner_know_the_same_units():
    assert set(of.UNITS) <= set(mi.UNITS)
