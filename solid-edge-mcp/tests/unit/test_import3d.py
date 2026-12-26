"""open_3d_file with mesh files (sizes, units), and the active body after a delete. No Solid Edge."""
import contextlib
import struct
from types import SimpleNamespace as NS

import pytest

from solid_edge_mcp.se import import3d, part

TRI = [((0, 0, 0), (2, 0, 0), (0, 1, 0)), ((0, 0, 0), (0, 1, 0), (0, 0, 4))]


def write(path, kind):
    if kind == "binary":
        path.write_bytes(b"x" * 80 + struct.pack("<I", len(TRI)) + b"".join(
            struct.pack("<12fH", 0, 0, 1, *(v for p in t for v in p), 0) for t in TRI))
    elif kind == "text":
        path.write_text("solid a\n" + "".join("facet normal 0 0 1\n outer loop\n" + "".join(f"  vertex {x} {y} {z}\n" for x, y, z in t)
                                              + " endloop\nendfacet\n" for t in TRI) + "endsolid a\n")
    else:
        path.write_text("# c\no thing\nvn 0 0 1\nv 0 0 0 0.5 0.5 0.5\nv 2 0 0\nv 0 1 0\nv 0 0 4\nf 1//1 2//1 3//1\nf 1 3 4\n")


@pytest.mark.parametrize("name,kind", [("a.stl", "binary"), ("a.stl", "text"), ("a.obj", "obj")])
def test_size_and_scale(tmp_path, name, kind):
    f = tmp_path / name
    write(f, kind)
    assert import3d.mesh_size(f) == pytest.approx([2, 1, 4])
    import3d.scale_mesh(f, 25.4)
    assert import3d.mesh_size(f) == pytest.approx([50.8, 25.4, 101.6])
    if kind == "obj":
        text = f.read_text()
        assert "vn 0 0 1" in text and "f 1//1 2//1 3//1" in text and "v 0.0 0.0 0.0 0.5 0.5 0.5" in text


def fake(monkeypatch, tmp_path, k):
    """A Solid Edge that reads 1 in the file as k mm."""
    opened, closed, n = [], [], iter(range(9))

    def opens(copy, tpl):
        size = [v * k / 1000 for v in import3d.mesh_size(import3d.Path(copy))]
        body = NS(Faces=lambda q: NS(Count=1), box=([0.0] * 3, size))
        doc = NS(ModelingMode=1, FullName="Part1", Path="", Models=[NS(Body=body, BodyName="Design Body_1", IsFacetBody=True)],
                 SuspendLiveRules=lambda v: None, Close=lambda save: closed.append(save))
        opened.append(copy)
        return doc
    monkeypatch.setattr(import3d, "require_allowed", lambda *a: "offline")
    monkeypatch.setattr(import3d.templates, "resolve_template", lambda *a, **q: tmp_path / "t.par")
    monkeypatch.setattr(import3d, "unique_scratch_path", lambda a, b, ext: tmp_path / f"copy{next(n)}{ext}")
    monkeypatch.setattr(import3d, "quiet_alerts", lambda app: contextlib.nullcontext())
    monkeypatch.setattr(import3d, "_construction_bodies", lambda doc: [])
    monkeypatch.setattr(import3d.part, "items", lambda c: list(c))
    monkeypatch.setattr(import3d.part, "_design_models", lambda doc: doc.Models)
    monkeypatch.setattr(import3d.part, "body_range", lambda b: b.box)
    return NS(Documents=NS(Count=0, OpenWithTemplate=opens)), opened, closed


def test_a_mesh_opens_and_says_its_size(tmp_path, monkeypatch):
    app, opened, closed = fake(monkeypatch, tmp_path, 25.4)
    write(tmp_path / "a.stl", "binary")
    r = import3d.open_3d_file(app, str(tmp_path / "a.stl"), "t")
    assert len(opened) == 1 and not closed and r["bodies"][0]["mesh"]
    assert "1 in the file = 1 in here" in r["size"] and "50.8 x 25.4 x 101.6" in r["size"] and "recreate_shape" in r["note"]


@pytest.mark.parametrize("k", [25.4, 1.0])
def test_units_win_over_what_solid_edge_takes(tmp_path, monkeypatch, k):
    app, opened, closed = fake(monkeypatch, tmp_path, k)
    write(tmp_path / "a.obj", "obj")
    before = (tmp_path / "a.obj").read_bytes()
    r = import3d.open_3d_file(app, str(tmp_path / "a.obj"), "t", "m")
    assert len(opened) == 2 and closed == [False] and r["bodies"][0]["size_mm"] == pytest.approx([2000, 1000, 4000])
    assert (tmp_path / "a.obj").read_bytes() == before


def test_units_refusals(tmp_path, monkeypatch):
    app, *_ = fake(monkeypatch, tmp_path, 1.0)
    write(tmp_path / "a.obj", "obj")
    (tmp_path / "b.step").write_text("x")
    with pytest.raises(ValueError, match="must be one of"):
        import3d.open_3d_file(app, str(tmp_path / "a.obj"), "t", "yard")
    with pytest.raises(ValueError, match="its own unit"):
        import3d.open_3d_file(app, str(tmp_path / "b.step"), "t", "mm")


@pytest.mark.parametrize("active,pending,expected", [([False, False], False, ["empty skipped"]), ([False, True], False, []), ([False, False], True, [])])
def test_a_body_is_active_again(monkeypatch, active, pending, expected):
    woken = []
    models = [NS(IsBodyActive=True, Body=None, ActivateBody=lambda: woken.append("wrong"))] + [
        NS(IsBodyActive=a, Body=object(), ActivateBody=lambda: woken.append("empty skipped")) for a in active]
    monkeypatch.setattr(part, "items", lambda c: iter(c.all))
    monkeypatch.setattr(part, "_PENDING_BODY", {"d": "NEW"} if pending else {})
    part._require_sync(NS(ModelingMode=1, FullName="d", Models=NS(all=models, Count=len(models), Item=lambda i: models[i - 1])))
    assert woken == expected


def test_the_new_body_may_be_named_again():
    assert not part._other_body("RING", "ring ") and not part._other_body(None, "A") and not part._other_body("RING", None)
    assert part._other_body("RING", "A")


@pytest.mark.parametrize("point,edge", [([50, 0, 0], 0), ([50, 0.9, 0], 0), ([50, 2.9, 0], 0), ([50, 5, 0], None), ([50, 19.5, 0], 1),
                                        ([50, 21.5, 0], None)])
def test_the_edge_beside_a_point(monkeypatch, point, edge):
    lines = [[[0, y, 0], [100, y, 0]] for y in (0, 20, 24)]
    monkeypatch.setattr(part, "find_edges", lambda doc, body: [(i, {}) for i in range(3)])
    monkeypatch.setattr(part, "_edge_line", lambda e: lines[e])
    if edge is None:
        with pytest.raises(ValueError, match="no edge of"):
            part.edges_near(None, "A", [point])
    else:
        assert [e for e, _ in part.edges_near(None, "A", [point])] == [edge]
