"""add_dimension / edit_dimension argument rules (no Solid Edge)."""
import pytest

from solid_edge_mcp.se import draft_dimension as D


@pytest.mark.parametrize("kind,n", [("distance", 2), ("length", 1), ("angle", 2), ("radius", 1), ("diameter", 1)])
def test_edge_count_per_kind(kind, n):
    D.check_dim_args(kind, [{"at": [0, 0]}] * n)
    with pytest.raises(ValueError, match=f"{n} edge"):
        D.check_dim_args(kind, [{"at": [0, 0]}] * (n + 1))


def test_unknown_kind_lists_kinds():
    with pytest.raises(ValueError, match="distance.*length.*angle"):
        D.check_dim_args("coordinate", [{"at": [0, 0]}])


def test_offset_in_inches():
    assert D.to_mm(0.5, "in") == pytest.approx(12.7)
    assert D.to_mm(10, "mm") == 10


def test_edit_refuses_style():
    with pytest.raises(ValueError, match="delete and add again"):
        D.check_edit_args(style="ANSI", prefix=None)
    with pytest.raises(ValueError, match="nothing"):
        D.check_edit_args()


def test_inner_angle():
    assert D.inner_angle_deg(270.0) == 90.0
    assert D.inner_angle_deg(45.0) == 45.0


def test_measures_vertical_from_lines():
    vertical_lines = [(None, 0, 0, 0, 10), (None, 5, 0, 5, 10)]
    horizontal_lines = [(None, 0, 0, 10, 0), (None, 0, 4, 10, 4)]
    assert D.measures_vertical(vertical_lines, None) is False      # gap along x -> horizontal dimension
    assert D.measures_vertical(horizontal_lines, None) is True
    assert D.measures_vertical(vertical_lines, True) is True        # explicit wins


def test_length_line_follows_the_edge():
    assert D.length_line_vertical((None, 0, 0, 10, 0), None) is False
    assert D.length_line_vertical((None, 0, 0, 0, 10), None) is True
