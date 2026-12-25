"""read_shape and compare_shapes as the tools run them, on stored bodies (Solid Edge replaced at the reading of faces)."""
import json
import types

import pytest

from solid_edge_mcp.se import shape_copy, shape_geom as G, shape_read as R
from test_shape_features import HERE, load
from test_shape_geom import Solid

NAMES = sorted(p.name.split(".")[0] for p in HERE.glob("*.json.gz"))


@pytest.fixture
def stored(monkeypatch, tmp_path):
    """{name: (faces, edges, volume mm3)} read as bodies of one part."""
    bodies = {}
    rng = lambda b: [[v / 1000 for v in p] for p in G.piece_box(*bodies[b][:2])]
    monkeypatch.setattr(R, "find_body", lambda doc, name: (name, name))
    monkeypatch.setattr(R, "extract", lambda b, dense=False: bodies[b][:2])
    monkeypatch.setattr(R.part, "body_range", rng)
    monkeypatch.setattr(R.part, "body_volume", lambda b: bodies[b][2] / 1e9)
    monkeypatch.setattr(R, "unique_scratch_path", lambda *a: tmp_path / "steps.json")
    return bodies


DOC = types.SimpleNamespace(FullName="Part1")


@pytest.mark.parametrize("name", NAMES)
def test_every_stored_body_is_reported(stored, name):
    stored[name] = load(name)
    for kw in ({}, {"units": "in", "faces": True}, {"piece": 1, "to_origin": True}):
        r = R.read_shape(DOC, name, **kw)
        json.dumps(r)
        assert r["shapes"] and r["rebuild"]["complete"] is not None
        assert r["rebuild"]["complete"] or all(isinstance(w, str) and "None" not in w for w in r["rebuild"]["left_out"])


def _boxes(hollow):
    s, volume = Solid(), 100 ** 3 + 30 ** 3
    square = lambda x, w: [[x, x], [x + w, x], [x + w, x + w], [x, x + w]]
    s.prism(square(0, 100), 0, 100)
    if hollow:
        n = len(s.faces)
        s.prism(square(20, 60), 20, 80)
        for f in s.faces[n:]:
            f["n"] = [-c for c in f["n"]]
        volume -= 60 ** 3
    s.prism([[200, 0], [230, 0], [230, 30], [200, 30]], 0, 30)
    return s.faces, s.edges, volume


def test_a_closed_hollow_belongs_to_its_piece(stored):
    stored.update(HOLLOW=_boxes(True), SOLID=_boxes(False))
    assert [R.read_shape(DOC, n)["pieces"] for n in stored] == [2, 2]
    run = lambda a, b, p=None: R.compare_shapes(DOC, a, DOC, b, piece_a=p, piece_b=p)
    assert not run("HOLLOW", "SOLID")["same"] and not run("HOLLOW", "SOLID", 1)["same"]
    assert run("HOLLOW", "SOLID", 2)["same"] and run("HOLLOW", "HOLLOW", 1)["same"]


@pytest.mark.parametrize("name", NAMES)
def test_looking_for_rounds_copes_with_every_face(name):
    faces, edges, _ = load(name)
    faces = faces + [{**faces[0], "id": -1, "kind": "cone", "r": 5.0, "r2": 45.0, "edges": []}]
    assert all(f["kind"] != "cone" for f in shape_copy.find_rounds(faces, edges))


def test_a_mesh_body_is_refused_with_a_reason():
    """[LIVE 2026-12-25] a .jt file came in as one face of this kind: no parameter range, no edges."""
    mesh = types.SimpleNamespace(Tag=7, Geometry=types.SimpleNamespace(Type=R.MESH_FACE))
    body = types.SimpleNamespace(Faces=lambda kind: types.SimpleNamespace(Count=1, Item=lambda i: mesh))
    with pytest.raises(ValueError, match="mesh"):
        R.extract(body)
