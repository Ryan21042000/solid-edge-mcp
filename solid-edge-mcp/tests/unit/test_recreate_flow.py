"""recreate_shape: what happens when a stage works, fails or raises (Solid Edge replaced by stand-ins)."""
import asyncio
import types

import pytest

from solid_edge_mcp.tools import shape3d


class Part:
    """The target part: just the names of its bodies."""

    def __init__(self):
        self.bodies: list[str] = []


@pytest.fixture
def world(monkeypatch):
    doc, src = Part(), Part()
    w = types.SimpleNamespace(doc=doc, src=src, plan={"ok": True, "steps": [1, 2], "why": [], "rounds": [], "round_sets": []},
                              sharp=None, build=None, compare={"same": True, "max_difference": 0.002}, copy_error=None)

    async def run(job, *a, **k):
        return job("app")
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
        doc.bodies += [name] if w.build is None else [f"{name} PART B"]
        return w.build

    def sharp(s, body, d, name, spots):
        d.bodies.append(sc.HELPER)
        return give(w.sharp)

    def copy(s, body, d, name):
        give(w.copy_error)
        d.bodies.append(name)

    def remove(d, names):
        d.bodies = [b for b in d.bodies if b not in names]
        return []

    def free(d, name):
        return name if name not in d.bodies else name + " 2"

    class Model:
        def __init__(self, name):
            object.__setattr__(self, "at", doc.bodies.index(name))

        def __setattr__(self, k, v):
            doc.bodies[self.at] = v
    monkeypatch.setattr(shape3d, "_build", build)
    monkeypatch.setattr(sc, "plan", lambda s, body, name: give(w.plan))
    monkeypatch.setattr(sc, "plan_without_rounds", sharp)
    monkeypatch.setattr(sc, "exact_copy", copy)
    monkeypatch.setattr(sc, "remove", remove)
    monkeypatch.setattr(sc, "free_name", free)
    monkeypatch.setattr(sc, "helpers", lambda d: [b for b in d.bodies if b.startswith(sc.HELPER)])
    monkeypatch.setattr(shape3d, "_made", lambda app, d, name: {"made": [b for b in doc.bodies if b.startswith(name)]})
    monkeypatch.setattr(shape3d.part, "_model_named", lambda d, name: Model(name))
    monkeypatch.setattr(shape3d.shape_read, "compare_shapes", lambda *a: give(w.compare))
    w.one = lambda exact=True: asyncio.run(shape3d._one("DOC", "SRC", "Seat", "SEAT", exact, 1.0))
    return w


def test_identical_rebuild(world):
    assert world.one() == {"body": "SEAT", "result": "rebuilt", "steps": 2, "max_difference": 0.002}
    assert world.doc.bodies == ["SEAT"]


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


def test_no_exact_copy_either_is_said_and_nothing_stays(world):
    world.build, world.copy_error = "step 1 (extrude): failed", RuntimeError("Solid Edge did not copy the body")
    r = world.one()
    assert r["result"] == "not made" and "body" not in r and len(r["why"]) == 2 and "no exact copy" in r["why"][-1]
    assert world.doc.bodies == []


def test_without_exact_copies(world):
    world.build = "step 1 (extrude): failed"
    assert world.one(exact=False)["result"] == "not made" and world.doc.bodies == []
