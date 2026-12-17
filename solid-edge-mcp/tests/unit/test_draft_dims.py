"""Overall drawing dimensions: logic without Solid Edge (round-off codes, outermost view edges)."""
import pytest

from solid_edge_mcp.se import draft_dims as D


def test_round_off_fraction_codes():   # DimFractionRoundOffTypeConstants: 1 -> 1 ... 1/64 -> 7
    assert D.round_off_code("1/64") == ("fraction", 7)
    assert D.round_off_code("1/16") == ("fraction", 5)
    assert D.round_off_code("1") == ("fraction", 1)


def test_round_off_decimal_places():
    assert D.round_off_code("0.01") == ("decimal", 2)
    assert D.round_off_code("0.5") == ("decimal", 1)


def test_round_off_rejects_nonsense():
    for bad in ("1/3", "abc", "1/128"):
        with pytest.raises(ValueError):
            D.round_off_code(bad)


class _Style:
    ProjectionOffsetGapAlignment = False
    ProjectionOffsetGap = 0.5


class _Dim:
    def __init__(self):
        self.TerminatorPosition = True
        self.BreakPosition = 3
        self.BreakDistance = 0.006
        self.Style = _Style()


def test_check_look_rejects_bad_values():
    D.check_look("inside", "center", 9.5)
    for kw in ({"arrows": "in"}, {"text_position": "middle"}, {"extension_gap": -1}, {"extension_gap": 80}):
        with pytest.raises(ValueError):
            D.check_look(**kw)


def test_look_sets_only_what_is_given_and_reads_back():
    d = _Dim()
    D._look(d, arrows="inside", text_position="center")
    assert (d.TerminatorPosition, d.BreakPosition, d.BreakDistance) == (False, 2, 0.5)
    assert d.Style.ProjectionOffsetGap == 0.5                  # untouched
    D._look(d, extension_align=True, extension_gap=9.5)
    assert d.Style.ProjectionOffsetGapAlignment is True and d.Style.ProjectionOffsetGap == 9.5
    D._look(d, text_position="start", arrows="outside")
    assert D.look_of(d) == {"arrows": "outside", "text_position": "start", "extension_align": True,
                            "extension_gap": 9.5}


def test_outer_edges_pick_extreme_and_longest():
    segs = [("L", 0, 0, 0, 100), ("Lshort", 0, 40, 0, 60), ("R", 50, 0, 50, 100), ("inner", 10, 5, 10, 95),
            ("B", 0, 0, 50, 0), ("T", 0, 100, 50, 100), ("diag", 0, 0, 50, 100)]
    e = D.outer_edges(segs)
    assert e["left"][0] == "L" and e["right"][0] == "R" and e["bottom"][0] == "B" and e["top"][0] == "T"


def test_outer_edges_missing_side_is_none():
    e = D.outer_edges([("B", 0, 0, 50, 0), ("T", 0, 100, 50, 100)])
    assert e["left"] is None and e["right"] is None and e["top"][0] == "T"


def test_level_picks_on_overlap_for_vertical_lines():   # live right view: tall left line, short clip line
    a = ("L", 177.51, 20.36, 177.51, 172.76)
    b = ("R", 180.69, 164.96, 180.69, 162.66)
    pa, pb, dist = D.level_picks(a, b)
    assert pa == pytest.approx((177.51, 164.96)) and pb == pytest.approx((180.69, 164.96))
    assert dist == pytest.approx(3.18)


def test_level_picks_horizontal_lines_use_right_end():
    a = ("B", 55.94, 20.36, 125.22, 20.36)
    b = ("T", 125.22, 172.76, 55.94, 172.76)
    pa, pb, dist = D.level_picks(a, b)
    assert pa == pytest.approx((125.22, 20.36)) and pb == pytest.approx((125.22, 172.76))
    assert dist == pytest.approx(152.4)


def test_inset_keeps_room_and_never_collapses():
    from solid_edge_mcp.se import draft_layout as L
    assert L.inset((10, 10, 410, 270), 20) == (30, 30, 390, 250)
    x0, y0, x1, y1 = L.inset((0, 0, 40, 40), 30)
    assert x1 - x0 > 0 and y1 - y0 > 0


def test_check_delete_rows():
    from solid_edge_mcp.se.draft_sheets import check_delete_rows
    assert check_delete_rows([2, 5, 3], 6) == [5, 3, 2]
    assert check_delete_rows(None, 3) == []
    for bad in ([0], [7], [2, 2], [1, 2, 3]):
        with pytest.raises(ValueError):
            check_delete_rows(bad, 3 if bad == [1, 2, 3] else 6)
