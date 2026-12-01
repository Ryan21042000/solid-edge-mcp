"""check_design's solid overlap test (_solid_overlap) with fake box shells - no Solid Edge."""
from __future__ import annotations

from solid_edge_mcp.se.design import _solid_overlap
from solid_edge_mcp.tools.batch import _short


class BoxShell:
    """Stand-in for a Solid Edge Shell: an axis box in mm; IsPointInside takes meters."""

    def __init__(self, lo, hi):
        self.lo, self.hi = lo, hi

    def IsPointInside(self, p_m):  # noqa: N802 - COM name
        return all(l < v * 1000 < h for l, v, h in zip(self.lo, p_m, self.hi))


class WedgeShell(BoxShell):
    """Half of a box cut on the diagonal x + z < size (a mitered board seen from the front)."""

    def IsPointInside(self, p_m):  # noqa: N802
        x, z = p_m[0] * 1000 - self.lo[0], p_m[2] * 1000 - self.lo[2]
        return super().IsPointInside(p_m) and x + z < self.hi[0] - self.lo[0]


def body(*shells):
    return {"pieces": [(s.lo, s.hi, s) for s in shells], "voids": []}


def test_touching_boxes_are_not_overlaps():
    a = body(BoxShell([0, 0, 0], [100, 100, 100]))
    b = body(BoxShell([100, 0, 0], [150, 100, 100]))
    assert _solid_overlap(a, b) == {}


def test_multi_piece_body_bounding_box_is_not_an_overlap():
    # two legs far apart in one body; a rail between them only touches each leg
    legs = body(BoxShell([0, 0, 0], [20, 20, 500]), BoxShell([480, 0, 0], [500, 20, 500]))
    rail = body(BoxShell([20, 0, 400], [480, 20, 450]))
    assert _solid_overlap(legs, rail) == {}


def test_real_overlap_is_reported_with_size_and_volume():
    a = body(BoxShell([0, 0, 0], [100, 100, 100]))
    c = body(BoxShell([-40, 0, 0], [10, 100, 50]))
    r = _solid_overlap(a, c)
    assert [round(v, 3) for v in r["size"]] == [10, 100, 50]
    assert abs(r["volume_mm3"] - 10 * 100 * 50) < 1


def test_miter_joint_boxes_overlap_but_solids_do_not():
    # two boards meeting on a 45 deg miter: boxes overlap fully, the solids are complementary wedges
    a = body(WedgeShell([0, 0, 0], [100, 100, 100]))

    class Other(BoxShell):
        def IsPointInside(self, p_m):  # noqa: N802
            return super().IsPointInside(p_m) and p_m[0] * 1000 + p_m[2] * 1000 > 100

    b = body(Other([0, 0, 0], [100, 100, 100]))
    assert _solid_overlap(a, b) == {}


def test_unreadable_body_falls_back():
    assert _solid_overlap(None, body(BoxShell([0, 0, 0], [1, 1, 1]))) is None


def test_build_steps_summary_keeps_surface_ids():
    s = _short({"surface_id": "S3", "kind": "skin", "area_mm2": 5.0, "design_body": {"name": "SHELL"}})
    assert s == {"surface_id": "S3", "design_body": {"name": "SHELL"}}
