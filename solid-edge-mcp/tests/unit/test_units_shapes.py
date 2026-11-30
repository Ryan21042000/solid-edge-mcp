"""Unit conversion and 2D shape math (no Solid Edge needed)."""
import math

import pytest

from solid_edge_mcp.core import units
from solid_edge_mcp.se import shapes


def test_length_and_angle_round_trip():
    assert units.m_to_mm(units.mm_to_m(123.4)) == pytest.approx(123.4)
    assert units.rad_to_deg(units.deg_to_rad(37.0)) == pytest.approx(37.0)
    assert units.pt_mm([0.001, 0.0254, -1.0]) == [1.0, 25.4, -1000.0]


def test_si_to_user_by_unit_type():
    assert units.si_to_user(1, 0.5) == (500.0, "mm")
    assert units.si_to_user(56, 1e-9) == (1.0, "mm3")
    assert units.si_to_user(999, 2.0) == (2.0, "SI(999)")
    assert units.si_to_user(1, None) == (None, "")
    assert units.user_to_si(1, 500.0) == pytest.approx(0.5)


def test_sharp_square_outline_area():
    pts = shapes.rounded_outline([[0, 0, 0], [100, 0, 0], [100, 100, 0], [0, 100, 0]], step=10, arc_step=1)
    assert abs(shapes.signed_area(pts)) == pytest.approx(10000.0, rel=1e-6)


def test_rounded_square_outline_area():
    r = 10.0
    pts = shapes.rounded_outline([[0, 0, r], [100, 0, r], [100, 100, r], [0, 100, r]], step=5, arc_step=0.5)
    exact = 100 * 100 - (4 - math.pi) * r * r
    assert abs(shapes.signed_area(pts)) == pytest.approx(exact, rel=2e-3)


def test_outline_needs_three_corners():
    with pytest.raises(ValueError):
        shapes.rounded_outline([[0, 0, 0], [1, 0, 0]], step=1, arc_step=1)


SQUARE = [[0, 0, 0], [100, 0, 0], [100, 50, 0], [0, 50, 0]]


def test_scaled_sections_scale_toward_anchor():
    secs = shapes.scaled_sections(SQUARE, [[0, 0], [100, 0]],
                                  [{"offset": 0, "scale": 1}, {"offset": 10, "scale": 0.5, "stretch": 0.8}],
                                  step=10, arc_step=1)
    assert [s["offset"] for s in secs] == [0, 10]
    assert len(secs[0]["points"]) == len(secs[1]["points"]) and secs[0]["split"] == secs[1]["split"]
    b0 = [p[1] for p in secs[0]["points"]]
    b1 = [p[1] for p in secs[1]["points"]]
    assert max(b0) == pytest.approx(50) and max(b1) == pytest.approx(25) and min(b1) == pytest.approx(0)
    a1 = [p[0] for p in secs[1]["points"]]
    assert max(a1) - min(a1) == pytest.approx(80)            # stretched about the middle
    assert (max(a1) + min(a1)) / 2 == pytest.approx(50)


@pytest.mark.parametrize("stations, anchor", [
    ([{"offset": 0}], [[0, 0], [1, 0]]),                                        # one station
    ([{"offset": 0}, {"offset": 0}], [[0, 0], [1, 0]]),                         # offsets not monotonic
    ([{"offset": 0}, {"offset": 5}, {"offset": 2}], [[0, 0], [1, 0]]),
    ([{"offset": 0}, {"offset": 5, "scale": 0}], [[0, 0], [1, 0]]),             # zero scale
    ([{"offset": 0}, {"offset": 5}], [[0, 0], [0, 0]]),                         # degenerate anchor
])
def test_scaled_sections_rejects_bad_input(stations, anchor):
    with pytest.raises(ValueError):
        shapes.scaled_sections(SQUARE, anchor, stations, step=10, arc_step=1)
