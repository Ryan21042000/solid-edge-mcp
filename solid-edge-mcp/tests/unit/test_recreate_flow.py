"""recreate_shape: what happens when a stage works, fails or raises (Solid Edge replaced by stand-ins)."""
import asyncio
import types

import pytest

from solid_edge_mcp.tools import shape3d


class Part:
    """A part: just the names of its bodies."""

    def __init__(self, name, app):
        self.bodies: list[str] = []
        self.FullName, self.app = name, app

    def Activate(self):
        self.app.ActiveDocument = self


@pytest.fixture
def world(monkeypatch):
    app = types.SimpleNamespace(ActiveDocument=None)
    doc, src = Part("DOC", app), Part("SRC", app)
    app.ActiveDocument = doc
    w = types.SimpleNamespace(app=app, doc=doc, src=src, plan={"ok": True, "steps": [1, 2], "why": [], "rounds": [], "round_sets": []},
                              sharp=None, build=None, compare={"same": True, "max_difference": 0.002}, copy_error=None)

    async def run(job, *a, **k):
        return job(app)
    sc = shape3d.shape_copy
    monkeypatch.setattr(shape3d, "_run", run)
    monkeypatch.setattr(shape3d, "_write", run)
    monkeypatch.setattr(shape3d, "resolve_document", lambda app, name: src if name == "SRC" else doc)
    monkeypatch.setattr(shape3d, "_scratch_doc", lambda app, name: doc)

    def give(v):
        if isinstance(v, Exception):
            raise v
        return v

    async def build(document, plan, name):
        doc.bodies += [name] if w.build is None else [f"{name} PART B", "BODY 7"]
        return w.build

    def sharp(s, body, d, name, spots):
        d.bodies.append(sc.HELPER)
        return give(w.sharp)

    def copy(s, body, d, name):
        give(w.copy_error)
        d.bodies.append(name)

    def remove(d, names):
        d.bodies = [b for b in d.bodies if b not in names or b in w.stuck]
        return [b for b in names if b in w.stuck]

    def free(d, name):
        return name if name not in d.bodies else name + " 2"

    class Model:
        def __init__(self, name):
            object.__setattr__(self, "at", doc.bodies.index(name))

        def __setattr__(self, k, v):
            doc.bodies[self.at] = v
    monkeypatch.setattr(shape3d, "_build", build)
    w.mesh = None
    monkeypatch.setattr(shape3d.mesh_copy, "mesh_of", lambda d, body: w.mesh)
    monkeypatch.setattr(sc, "plan", lambda s, body, name: give(w.plan))
    monkeypatch.setattr(sc, "plan_without_rounds", sharp)
    monkeypatch.setattr(sc, "exact_copy", copy)
    monkeypatch.setattr(sc, "remove", remove)
    monkeypatch.setattr(sc, "free_name", free)
    monkeypatch.setattr(sc, "helpers", lambda d: [b for b in d.bodies if b.startswith(sc.HELPER)])
    monkeypatch.setattr(sc, "bodies", lambda d: set(d.bodies))
    monkeypatch.setattr(sc, "close_pending", lambda d: None)
    monkeypatch.setattr(sc, "marks", lambda: "before")
    monkeypatch.setattr(sc, "tidy", lambda d, since: w.tidied.append(since))
    monkeypatch.setattr(shape3d.part, "_model_named", lambda d, name: Model(name))
    monkeypatch.setattr(shape3d.shape_read, "compare_shapes", lambda *a, in_place: give(w.compare))
    w.seen, w.stuck, w.tidied = {}, set(), []
    w.one = lambda exact=True: asyncio.run(shape3d._one("DOC", "SRC", "Seat", "SEAT", exact, 1.0, w.seen))
    return w


def test_identical_rebuild(world):
    assert world.one() == {"body": "SEAT", "result": "rebuilt", "steps": 2, "max_difference": 0.002}
    assert world.doc.bodies == ["SEAT"]


def test_the_source_part_in_front_gives_way_and_nobody_else_does(world):
    world.app.ActiveDocument = world.src
    assert world.one()["result"] == "rebuilt" and world.app.ActiveDocument is world.doc
    other = world.app.ActiveDocument = Part("USER", world.app)
    world.one()
    assert world.app.ActiveDocument is other


def test_an_equal_piece_goes_the_way_the_first_one_did(world):
    calls = []
    real = shape3d.shape_copy.plan_without_rounds
    shape3d.shape_copy.plan_without_rounds = lambda *a: calls.append(a[-1]) or real(*a)
    world.plan = {"ok": False, "steps": [], "why": ["3 of 9 faces"], "rounds": [], "round_sets": [["a"], ["b"]], "sign": (1, 2)}
    world.sharp = {"ok": False, "steps": [], "why": ["2 of 5 faces"], "rounds": []}
    assert world.one()["result"] == "copied exactly" and calls == [["a"], ["b"]]
    second = world.one()
    assert second["result"] == "copied exactly" and second["why"] == ["3 of 9 faces", "2 of 5 faces"] and len(calls) == 2
    world.plan["sign"], world.sharp = (3, 4), {"ok": False, "why": ["none comes off"], "steps": [], "stuck": True}
    world.one()
    assert calls[2:] == [["a"]]                              # what can't come off alone won't come off with more


def test_rounds_go_back_on_and_the_helper_goes(world):
    world.plan = {"ok": False, "steps": [], "why": ["3 of 9 faces fit no simple feature"], "rounds": [], "round_sets": [[[0, 0, 0]]]}
    world.sharp = {"ok": True, "steps": [1, 2, 3], "why": [], "rounds": [{"radius": 4, "near": []}], "round_sets": []}
    assert world.one()["steps"] == 4 and world.doc.bodies == ["SEAT"]


@pytest.mark.parametrize("change, why", [
    ({"plan": RuntimeError("E_FAIL while reading")}, "E_FAIL while reading"),
    ({"plan": {"ok": False, "steps": [], "why": ["a"], "rounds": [], "round_sets": [[[0, 0, 0]]]},
      "sharp": RuntimeError("E_FAIL at the rounds")}, "E_FAIL at the rounds"),
    ({"build": "step 2 (loft): no solid"}, "no solid"),
    ({"compare": RuntimeError("too many faces")}, "the comparison failed"),
    ({"compare": {"same": False, "surfaces": 5, "only_in_a": [{"kind": "plane"}]}}, "1 surfaces missing"),
])
def test_whatever_goes_wrong_ends_in_the_exact_copy_with_a_reason(world, change, why):
    vars(world).update(change)
    r = world.one()
    assert (r["result"], r["body"]) == ("copied exactly", "SEAT") and any(why in x for x in r["why"])
    assert world.doc.bodies == ["SEAT"]                      # no helper, no half-built body stays


def test_bodies_that_were_there_before_stay_whatever_their_name(world):
    world.doc.bodies, world.build = ["SEAT TOOL 9", "SEAT PART 1"], "step 1 (extrude): failed"
    assert world.one()["body"] == "SEAT" and world.doc.bodies == ["SEAT TOOL 9", "SEAT PART 1", "SEAT"]


def test_a_helper_that_stays_is_reported_and_surfaces_and_planes_go(world):
    world.plan = {"ok": False, "steps": [], "why": ["3 of 9 faces"], "rounds": [], "round_sets": [[[0, 0, 0]]]}
    world.sharp = {"ok": True, "steps": [1], "why": [], "rounds": [], "round_sets": []}
    world.stuck = {shape3d.shape_copy.HELPER}
    r = world.one()
    assert r["result"] == "rebuilt" and r["leftover_bodies"] == [shape3d.shape_copy.HELPER] and world.tidied == ["before"]


def test_a_body_that_could_not_be_read_teaches_nothing_about_the_next_one(world):
    world.plan = {"ok": False, "steps": [], "why": ["E_FAIL"], "rounds": [], "round_sets": []}
    assert world.one()["why"] == ["E_FAIL"] and world.seen == {}
    world.plan = {**world.plan, "why": ["1800 faces: too many to read"]}
    assert world.one()["why"] == ["1800 faces: too many to read"]


def test_no_exact_copy_either_is_said_and_nothing_stays(world):
    world.build, world.copy_error = "step 1 (extrude): failed", RuntimeError("Solid Edge did not copy the body")
    r = world.one()
    assert r["result"] == "not made" and "body" not in r and len(r["why"]) == 2 and "no exact copy" in r["why"][-1]
    assert world.doc.bodies == []


def test_without_exact_copies(world):
    world.build = "step 1 (extrude): failed"
    assert world.one(exact=False)["result"] == "not made" and world.doc.bodies == []


# ---- a body of triangles ---------------------------------------------------------
@pytest.fixture
def mesh(world, monkeypatch):
    w = world
    w.mesh = "TRIANGLES"
    w.native = {"steps": [1, 2, 3], "missing": [], "notes": ["n"]}
    w.skin = {"surfaces": [1, 2], "flats": [3], "notes": ["s"], "filled": []}
    w.gaps = [{"corners_max": 0.01, "corners_median": 0.001, "back_max": 0.1, "volume_pct": 100.1, "at": [0, 0, 0]}]
    mc = shape3d.mesh_copy

    def give(v):
        if isinstance(v, Exception):
            raise v
        return v
    monkeypatch.setattr(shape3d, "quiet_alerts", lambda app: __import__("contextlib").nullcontext())
    monkeypatch.setattr(mc, "without_chips", lambda m: (m, ["a chip"]))
    monkeypatch.setattr(mc, "capped", lambda m: (m, []))
    monkeypatch.setattr(mc, "depth", lambda m: 0.05)
    monkeypatch.setattr(mc, "triangles", lambda b: "FACETS")
    monkeypatch.setattr(mc, "gaps", lambda a, b: w.gaps.pop(0) if len(w.gaps) > 1 else w.gaps[0])
    monkeypatch.setattr(mc, "sew", lambda d, name, sk: d.bodies.append(name) or [])
    monkeypatch.setattr(shape3d.mesh_faces, "plan_mesh", lambda m, name: give(w.native))
    monkeypatch.setattr(shape3d.mesh_grid, "skin_of", lambda m, cells=None: give(w.skin))
    monkeypatch.setattr(shape3d.part, "_model_named", lambda d, name: types.SimpleNamespace(Body=None))
    return w


def one(w):
    return asyncio.run(shape3d._one("DOC", "SRC", "A", "A", True, 1.0, {}))


def test_a_finer_grid_is_tried_only_when_surfaces_fold(monkeypatch):
    folds, tried = {"coarse": [1, 2], "middle": [1], "fine": []}, []

    def skin(m, cells=None):
        tried.append(m)
        if m == "broken":
            raise ValueError("no grid")
        return {"name": m, "folds": folds[m]}
    monkeypatch.setattr(shape3d.mesh_grid, "skin_of", skin)
    assert shape3d._best_skin(["fine", "coarse"])["name"] == "fine" and tried == ["fine"]
    assert shape3d._best_skin(["broken", "coarse", "middle"])["name"] == "middle"
    with pytest.raises(ValueError, match="no grid"):
        shape3d._best_skin(["broken"])


FAR = {"corners_max": 5.0, "corners_median": 0.1, "back_max": 5.0, "volume_pct": 100.0, "at": [1, 2, 3]}


def test_mesh_of_a_plain_piece_becomes_native_steps(mesh):
    r = one(mesh)
    assert (r["result"], r["as"], r["steps"], r["max_distance"]) == ("rebuilt", "native features", 3, 0.01)
    assert r["notes"] == ["a chip", "n"] and mesh.doc.bodies == ["A"]


def test_mesh_of_a_sculpted_piece_becomes_smooth_surfaces(mesh):
    mesh.native = {"steps": [], "missing": ["64 faces"], "notes": []}
    r = one(mesh)
    assert (r["result"], r["as"]) == ("rebuilt", "3 smooth surfaces") and "64 faces" in r["why"][0] and mesh.doc.bodies == ["A"]


def test_mesh_rebuild_too_far_away_goes_and_the_next_way_is_tried(mesh):
    mesh.gaps = [FAR, mesh.gaps[0]]
    r = one(mesh)
    assert r["as"] == "3 smooth surfaces" and "5.00 mm away" in r["why"][0] and mesh.doc.bodies == ["A"]


def test_mesh_partly_native_when_nothing_else_works(mesh):
    mesh.native["missing"], mesh.skin, mesh.gaps = ["a notch"], ValueError("no grid"), [FAR]
    r = one(mesh)
    assert (r["result"], r["missing"]) == ("partly rebuilt", ["a notch"]) and mesh.doc.bodies == ["A"]


def test_mesh_a_guessed_place_does_not_count_as_wrong_but_a_small_one_is_still_measured(mesh):
    mesh.native["missing"], mesh.gaps = ["all"], [FAR]
    mesh.skin["filled"] = [{"off": 30.0}]
    assert one(mesh)["result"] == "rebuilt"
    mesh.doc.bodies.clear()
    mesh.skin["filled"], mesh.native["steps"] = [{"off": 0.2}], []
    r = one(mesh)
    assert r["result"] == "not made" and len(r["why"]) == 3 and mesh.doc.bodies == []
