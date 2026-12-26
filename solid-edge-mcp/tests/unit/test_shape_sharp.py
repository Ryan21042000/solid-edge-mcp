"""shape_sharp: a body with eased edges becomes the sharp one by arithmetic (no Solid Edge)."""
import itertools
import math
import types

import pytest

from solid_edge_mcp.se import shape_copy, shape_cuts, shape_sharp
from solid_edge_mcp.se import shape_features as F
from solid_edge_mcp.se import shape_geom as G
from test_shape_features import load
from test_shape_geom import Q, Solid

A, B, C, R = 90.0, 50.0, 30.0, 3.0


def eased_box():
    """A block with all twelve edges rounded: 6 flat faces, 12 quarter rods, 8 corner balls."""
    s, size = Solid(), (A, B, C)
    at = {(ax, sg): s.face("plane", [size[k] / 2 if k != ax else size[k] * (sg > 0) for k in range(3)], [sg * (k == ax) for k in range(3)],
                           math.prod(size[k] - 2 * R for k in range(3) if k != ax)) for ax in range(3) for sg in (-1, 1)}
    ball = {c: s.face("sphere", [R if g < 0 else m - R for g, m in zip(c, size)], [0, 0, 1], math.pi * R * R / 2, r=R)
            for c in itertools.product((-1, 1), repeat=3)}

    def corner(c, out):
        """Where the ball of corner c touches the flat face that looks along axis `out`."""
        return [(R if g < 0 else m - R) + (g * R if k == out else 0) for k, (g, m) in enumerate(zip(c, size))]
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3
        for gu, gv in itertools.product((-1, 1), repeat=2):
            lo, hi = (tuple({ax: g, u: gu, v: gv}[k] for k in range(3)) for g in (-1, 1))
            m = [size[k] / 2 if k == ax else corner(lo, None)[k] + R * math.sqrt(.5) * lo[k] for k in range(3)]
            rod = s.face("cylinder", m, [0, 0, 1], math.pi / 2 * R * (size[ax] - 2 * R), axis=[float(k == ax) for k in range(3)],
                         base=corner(lo, None), r=R, sweep=math.pi / 2, samples=[(m, [0, 0, 1])])
            for out, g in ((u, gu), (v, gv)):
                s.edge("line", [corner(lo, out), corner(hi, out)], at[out, g], rod)
            for c in (lo, hi):
                s.edge("circle", [corner(c, u), corner(c, v)], ball[c], rod, center=corner(c, None), axis=[float(k == ax) for k in range(3)], r=R)
    return s


def test_a_block_with_eased_edges_is_a_block_again():
    s = eased_box()
    faces, edges, volume = shape_sharp.sharpened(s.faces, s.edges, [f for f in s.faces if f["kind"] != "plane"])
    assert len(faces) == 6 and len(edges) == 12 and volume == pytest.approx(A * B * C)
    assert sorted({tuple(round(v, 6) for v in p) for e in edges.values() for p in e["pts"]}) == sorted(itertools.product((0, A), (0, B), (0, C)))
    r = F.read(faces, edges, volume)
    assert r["complete"] and r["explained_pct"] == pytest.approx(100)


def test_only_some_edges_are_rounded():
    s = Solid().prism([[10, 0], [90, 0, Q], [100, 10], [100, 50, Q], [90, 60], [10, 60, Q], [0, 50], [0, 10, Q]], 0, 18)
    faces, edges, volume = shape_sharp.sharpened(s.faces, s.edges, [f for f in s.faces if f["kind"] == "cylinder"])
    assert len(faces) == 6 and len(edges) == 12 and volume == pytest.approx(100 * 60 * 18)


def test_a_round_beside_a_hole_leaves_the_hole_alone():
    s = Solid().prism([[10, 0], [100, 0], [100, 60], [0, 60], [0, 10, Q]], 0, 18).hole(50, 30, 8)
    for cap in (s.lo, s.hi):
        rings = [[e for e in cap["edges"] if s.edges[e]["closed"] == closed] for closed in (False, True)]
        cap["loops"] = [{"outer": True, "edges": rings[0]}, {"outer": False, "edges": rings[1]}]
    rounds = [f for f in s.faces if f["kind"] == "cylinder" and f["sweep"] < 2]
    faces, edges, volume = shape_sharp.sharpened(s.faces, s.edges, rounds)
    assert volume is None and sorted(f["kind"] for f in faces) == ["cylinder"] + ["plane"] * 6
    top = next(f for f in faces if f["n"] == [0, 0, 1])
    assert top["area"] == pytest.approx(100 * 60 - math.pi * 16, abs=.5) and len(edges) == len(s.edges) - 3


def test_rounds_against_a_curved_side_are_left_to_solid_edge():
    s = Solid().prism([[0, 0], [100, 0], [100, 50, Q], [90, 60], [0, 60]], 0, 18)
    side = next(f for f in s.faces if f["kind"] == "cylinder")
    flat = next(f for f in s.faces if f["kind"] == "plane" and f["n"][0] > .9)
    rod = s.face("cylinder", [100, 50, 9], [1, 0, 0], 1.0, axis=[0, 0, 1], base=[99, 50, 0], r=1.0, sweep=1.0, samples=[])
    e = next(e for e in s.edges.values() if set(e["faces"]) == {side["id"], flat["id"]})     # a small round between the curve and the flat
    e["faces"] = [flat["id"], rod["id"]]
    rod["edges"].append(e["id"])
    side["edges"].remove(e["id"])
    s.edge("line", [[99.9, 50.5, 0], [99.9, 50.5, 18]], side, rod)
    assert shape_sharp.sharpened(s.faces, s.edges, [rod]) is None


@pytest.fixture
def frame():
    return load("eased_frame")


def test_a_wood_frame_with_every_edge_eased_reads_as_legs_and_a_rail(frame):
    faces, edges, volume = frame
    rounds = shape_copy.find_rounds(faces, edges)
    sharp, es, v = shape_sharp.sharpened(faces, edges, rounds)
    assert len(rounds) > 25 and all(f["kind"] == "plane" for f in sharp) and v > volume
    assert abs(v - (640 * 36 * 42 + 2 * 150 / 6 * (30 * 24 + 58 * 36 + 4 * 44 * 30))) < 1      # rail + two legs (prismoid rule)
    p = shape_copy._plan(sharp, es, v, "FRAME")
    assert p["ok"] and [s["tool"] for s in p["steps"]].count("loft") == 2


def test_the_plan_goes_on_by_arithmetic_when_solid_edge_refuses_the_rounds(frame, monkeypatch):
    faces, edges, volume = frame
    rounds = shape_copy.find_rounds(faces, edges)
    asked = []
    monkeypatch.setattr(shape_copy, "exact_copy", lambda *a: "HELPER")
    monkeypatch.setattr(shape_copy, "free_name", lambda doc, name: name)
    monkeypatch.setattr(shape_copy.part, "_model_named", lambda doc, name: types.SimpleNamespace(Body=None))
    monkeypatch.setattr(shape_copy.shape_read, "extract", lambda body: (faces, edges))
    monkeypatch.setattr(shape_copy, "_take_off", lambda doc, name, some: asked.append(len(some)) or len(faces))
    p = shape_copy.plan_without_rounds(None, "FRAME", None, "FRAME", [f["pt"] for f in rounds])
    assert asked and p["ok"] and p["helper"] == "HELPER" and p["faces"] == len(faces)
    assert [(g["radius"], len(g["near"])) for g in p["rounds"]] == [(2.2, 2), (1.4, 28)]              # 24 edges and the 4 arcs at the ends of the 2.2
    at = [math.dist(q, (2.2 * (1 - math.sqrt(.5)), 2.2 * (1 - math.sqrt(.5)), z)) for q in p["rounds"][1]["near"] for z in (0, 192)]
    assert sum(d < 1e-3 for d in at) == 2
    monkeypatch.setattr(shape_sharp, "sharpened", lambda *a: None)
    p = shape_copy.plan_without_rounds(None, "FRAME", None, "FRAME", [f["pt"] for f in rounds])
    assert not p["ok"] and p["stuck"]


def test_two_slanted_faces_in_one_plane_are_one_cut(frame):
    """Seen from the front the frame is one outline, and the legs' slanted backs, both in one plane, are cut off it."""
    faces, edges, _ = frame
    sharp, es, _ = shape_sharp.sharpened(faces, edges, shape_copy.find_rounds(faces, edges))
    r = shape_cuts.read(sharp, es, G.FRAMES["front"])
    trims = [c for c in r["cuts"] if c["op"] == "trim"]
    assert len(trims) == 1 and len(trims[0]["faces"]) == 2 and not r["open"]


def test_a_chain_of_rounds_that_comes_off_in_part_is_taken_off_whole(frame, monkeypatch):
    """[LIVE 2026-12-26] Solid Edge took 42 of the 50 rounds off; the 8 left in the outline moved the ends of the edges to be rounded again."""
    faces, edges, volume = frame
    rounds = shape_copy.find_rounds(faces, edges)
    some = [f for f in rounds if f["kind"] != "cylinder" or abs(f["axis"][1]) < 0.9]
    assert 0 < len(some) < len(rounds)
    monkeypatch.setattr(shape_copy, "exact_copy", lambda *a: "HELPER")
    monkeypatch.setattr(shape_copy, "free_name", lambda doc, name: name)
    monkeypatch.setattr(shape_copy.part, "_model_named", lambda doc, name: types.SimpleNamespace(Body=None))
    monkeypatch.setattr(shape_copy.part, "body_volume", lambda body: volume / 1e9)
    monkeypatch.setattr(shape_copy.shape_read, "extract", lambda body: (faces, edges))
    monkeypatch.setattr(shape_copy, "_take_off", lambda doc, name, these: len(faces) - 42)
    real, seen = shape_copy._plan, []
    monkeypatch.setattr(shape_copy, "_plan", lambda f, *rest: seen.append(len(f)) or ({"ok": True, "steps": ["partly"], "readings": []}
                                                                                    if len(f) == len(faces) else real(f, *rest)))
    p = shape_copy.plan_without_rounds(None, "FRAME", None, "FRAME", [f["pt"] for f in some])
    assert p["ok"] and p["steps"] != ["partly"] and seen == [62, 12]
    assert sum(len(g["near"]) for g in p["rounds"]) == 30
