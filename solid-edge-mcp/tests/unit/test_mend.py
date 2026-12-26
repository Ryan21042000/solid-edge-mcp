"""mend: holes that refused patches leave in a smooth skin (Solid Edge replaced by stand-ins)."""
import numpy as np
import pytest

from solid_edge_mcp.se import mend, mesh_copy as mc


def patch(x, y, w=10.0, d=10.0):
    """A flat patch with corners (x, y) .. (x + w, y + d)."""
    k = [0.0, 0.0, 1.0, 1.0]
    return {"poles": [[x + a * w, y + b * d, 0.0] for b in (0, 1) for a in (0, 1)], "nu": 2, "nv": 2, "ou": 2, "ov": 2, "ku": k, "kv": k, "w": None}


FIELD = [patch(10 * i, 10 * j) for j in range(4) for i in range(4)]     # 0 1 2 3 / 4 5 6 7 / 8 ...


class Coll(list):
    Count = property(len)

    def Item(self, i):
        return self[i - 1]


class Feat:
    def __init__(self, cons, item):
        self.cons, self.item = cons, item

    def Delete(self):
        self.cons.remove(self.item)


class Body:
    def __init__(self, edges):
        self.edges = edges

    def Edges(self, _):
        return Coll(self.edges)

    def Faces(self, _):
        return Coll([1])


class Cons(Coll):
    """Constructions: refuses to fill openings with these numbers of edges."""

    def __init__(self, refused=()):
        self.refused, self.asked, self.SurfaceByBoundaries = refused, [], self

    def put(self, edges):
        item = type("Item", (), {"Body": Body(edges)})()
        self.append(item)
        return Feat(self, item)

    def Add(self, n, edges):
        self.asked.append(n)
        if n in self.refused:
            raise RuntimeError("E_NOINTERFACE")
        return self.put(edges), "tuple"


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(mend.dome, "_three", lambda e: e)

    def make(missing, refused=()):
        cons, at = Cons(refused), {}
        for k, s in enumerate(FIELD):
            if k not in missing:
                cons.put([[x[0].tolist(), x[100].tolist(), x[200].tolist()] for x in mend.sides(s)])
                at[k] = len(cons)
        return type("Doc", (), {"Constructions": cons})(), at
    return make


def test_the_patches_beside_a_patch_share_a_border_not_a_corner():
    assert mend.beside(FIELD, [5]) == [1, 4, 6, 9] and mend.beside(FIELD, [0]) == [1, 4]
    assert mend.beside(FIELD + [patch(10, 20.5)], [5]) == [1, 4, 6, 9]


def test_a_longer_neighbour_counts_too():
    assert mend.beside([patch(0, 0), patch(10, -5, 10, 30)], [0]) == [1]


def test_missing_patches_side_by_side_are_one_hole():
    assert mend.groups(FIELD, [5, 15, 6]) == [[5, 6], [15]]


def test_a_border_that_is_a_point_is_no_side():
    s = patch(0, 0)
    s["poles"][1] = s["poles"][0]
    assert len(mend.sides(s)) == 3


def test_a_hole_is_filled_between_its_neighbours(world):
    doc, at = world([5])
    made, notes = mend.fill(doc, FIELD, at, [5])
    assert doc.Constructions.asked == [4] and list(made) == [-16] and at[-16] == 16 and len(at) == 16
    assert len(notes) == 1 and notes[0].startswith("1 surface(s) near [")


def test_a_refused_sliver_takes_one_neighbour_with_it(world):
    doc, at = world([5], refused=(4,))
    made, notes = mend.fill(doc, FIELD, at, [5])
    assert doc.Constructions.asked == [4, 6] and len(made) == 1 and len(at) == 15 and notes[0].startswith("2 surface(s)")
    assert [k for k in range(16) if k not in at] == [5, 6]     # patch 1 lies at the rim of the field: no closed opening


def test_an_opening_that_is_not_closed_is_never_tried(world):
    doc, at = world([0])                                     # at the rim of the field: two edges only
    with pytest.raises(RuntimeError, match="can't be filled: its neighbours don't make a closed opening"):
        mend.fill(doc, FIELD, at, [0])
    assert doc.Constructions.asked == []


def test_few_patches_may_be_missing():
    assert [mend.allowed(n) for n in (6, 30, 99, 1865)] == [1, 2, 4, 37]


def test_refused_patches_are_left_out_until_there_are_too_many(world, monkeypatch):
    doc, _ = world(range(16))
    bad = {5}

    def make(d, s):
        if FIELD.index(s) in bad:
            raise RuntimeError("E_FAIL")
        return d.Constructions.put([])
    monkeypatch.setattr(mc.sp, "make", make)
    feats = {}
    at, missing = mc._patches(doc, FIELD, feats)
    assert missing == [5] and at[4] == 5 and at[6] == 6 and sorted(feats) == sorted(at)
    assert mc._drop(list(feats.values())) == 0 and len(doc.Constructions) == 0
    bad.add(6)
    with pytest.raises(RuntimeError, match="E_FAIL"):
        mc._patches(doc, FIELD, {})


def test_edges_meet_end_to_end():
    ring = [[[0, 0, 0], [1, 0, 0], [2, 0, 0]], [[2, 0, 0], [2, 2, 0], [0, 3, 0]], [[0, 3, 0], [0, 1, 0], [0, 0, 0.001]]]
    assert mend.closed(ring) and not mend.closed(ring[:2]) and not mend.closed([])
    assert np.isclose(mend.sides(patch(0, 0))[0][-1], [10, 0, 0]).all()
