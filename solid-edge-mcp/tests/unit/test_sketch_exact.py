"""sketch_profile exact=true: lines + true tangent arcs from corners + radii (no Solid Edge)."""
import math

import pytest

from solid_edge_mcp.se.sketch_exact import fillet_closed


def test_square_one_rounded_corner_area_and_counts():
    segs, area = fillet_closed([(0, 0, 0), (100, 0, 10), (100, 100, 0), (0, 100, 0)])
    assert sum(s[0] == "line" for s in segs) == 4 and sum(s[0] != "line" for s in segs) == 1
    assert area == pytest.approx(100 * 100 - (4 - math.pi) * 100 / 4)


def test_segments_chain_end_to_end():
    segs, _ = fillet_closed([(0, 0, 5), (60, 0, 5), (60, 40, 5), (0, 40, 5)])

    def ends(s):
        return (s[1], s[2]) if s[0] == "line" else ((s[2], s[3]) if s[0] == "arc" else (s[3], s[2]))
    pts = [ends(s) for s in segs]
    for (_, b), (a, _) in zip(pts, pts[1:] + pts[:1]):
        assert math.dist(a, b) < 1e-9


def test_clockwise_input_is_turned_and_arc_tangent_points_on_radius():
    segs, area = fillet_closed([(0, 0, 0), (0, 50, 0), (50, 50, 0), (50, 0, 8)])   # clockwise
    assert area > 0
    arc = next(s for s in segs if s[0] == "arc")
    assert math.dist(arc[1], arc[2]) == pytest.approx(8) and math.dist(arc[1], arc[3]) == pytest.approx(8)


def test_concave_corner_arc_adds_area():
    # L shape, inside corner at (20, 20) rounded r = 5
    pts = [(0, 0, 0), (60, 0, 0), (60, 20, 0), (20, 20, 5), (20, 60, 0), (0, 60, 0)]
    segs, area = fillet_closed(pts)
    assert any(s[0] == "arc_rev" for s in segs)
    assert area == pytest.approx(60 * 20 + 20 * 40 + (1 - math.pi / 4) * 25)


def test_radius_too_big_refused():
    with pytest.raises(ValueError):
        fillet_closed([(0, 0, 30), (40, 0, 30), (40, 40, 0), (0, 40, 0)])
