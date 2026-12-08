"""Drawing layout maths (no Solid Edge): fit-to-page scale, free area beside the title block, view placement."""
import pytest

from solid_edge_mcp.se import draft_layout as L

NIGHTSTAND = (508.0, 482.6, 711.2)          # 20 x 19 x 28 in
TEMPLATE_AREA = (10.0, 10.0, 345.5, 269.4)


def test_fit_scale_rounds_reciprocal_up():
    assert abs(1 / L.fit_scale(1 / 7.34) - 7.4) < 1e-9
    assert abs(1 / L.fit_scale(1 / 137) - 140) < 1e-9
    assert L.fit_scale(1 / 8) == 0.125
    assert L.fit_scale(3.47) == 3.4


def test_parse_and_text():
    assert L.parse_scale("1:8") == 0.125 and L.parse_scale("2:1") == 2.0 and L.parse_scale(0.2) == 0.2
    assert L.scale_text(0.125) == "1:8" and L.scale_text(0.4) == "1:2.5" and L.scale_text(2.0) == "2:1"
    with pytest.raises(ValueError):
        L.parse_scale("eight")
    with pytest.raises(ValueError):
        L.parse_scale(0)


def test_free_area_right_title_strip():   # spike: sheet 431.8 x 279.4, title text x 355-425
    a = L.free_area(431.8, 279.4, [(355.5, 9.6, 425.4, 249.9), (413.0, 9.6, 425.4, 11.6)])
    assert a == pytest.approx((10, 10, 345.5, 269.4))


def test_free_area_bottom_title_block():
    a = L.free_area(431.8, 279.4, [(250.0, 5.0, 425.0, 60.0)])
    assert a == pytest.approx((10, 70, 421.8, 269.4))


def test_free_area_no_title():
    assert L.free_area(431.8, 279.4, []) == pytest.approx((10, 10, 421.8, 269.4))


def _inside(b, area):
    return area[0] - 0.01 <= b[0] and b[2] <= area[2] + 0.01 and area[1] - 0.01 <= b[1] and b[3] <= area[3] + 0.01


def test_plan_nightstand_fits_page():
    p = L.plan_views(NIGHTSTAND, TEMPLATE_AREA, ["top", "front", "right", "dimetric"])
    assert 1 / 9 < p["scale"] < 1 / 4
    boxes = L.view_boxes(NIGHTSTAND, p)
    assert set(boxes) == {"top", "front", "right", "dimetric"}
    assert all(_inside(b, TEMPLATE_AREA) for b in boxes.values())
    assert not L.overlaps(list(boxes.values()))
    assert boxes["top"][1] > boxes["front"][3] and boxes["right"][0] > boxes["front"][2]
    assert p["dimetric_scale"] <= p["scale"]


def test_plan_given_scale_and_subset():
    p = L.plan_views(NIGHTSTAND, TEMPLATE_AREA, ["front", "dimetric"], scale=0.1)
    assert p["scale"] == 0.1 and set(p["centers"]) == {"front", "dimetric"}


def test_plan_needs_front_for_folds():
    with pytest.raises(ValueError):
        L.plan_views((500, 500, 500), TEMPLATE_AREA, ["top"])
    with pytest.raises(ValueError):
        L.plan_views((500, 500, 500), TEMPLATE_AREA, ["front", "iso"])


@pytest.mark.parametrize("size", [(5000, 900, 800), (762, 34.9, 1676.4), (20, 20, 5), (300, 300, 300)])
def test_plan_any_part_stays_inside(size):
    p = L.plan_views(size, TEMPLATE_AREA, ["top", "front", "right", "dimetric"])
    boxes = L.view_boxes(size, p)
    assert all(_inside(b, TEMPLATE_AREA) for b in boxes.values()), boxes
    assert not L.overlaps(list(boxes.values()))


def test_overlaps():
    assert L.overlaps([(0, 0, 10, 10), (5, 5, 20, 20)])
    assert not L.overlaps([(0, 0, 10, 10), (11, 0, 20, 10)])


def test_avoid_shrinks_area_below_top_tables():   # CompanyDraft MAIN VIEWS tables (probe 2026-12-08)
    a = L.avoid(TEMPLATE_AREA, [(6, 234, 79, 273), (99, 258, 199, 273), (356, 54, 424, 173), (-121, 7, -39, 13)])
    assert a == pytest.approx((10, 10, 345.5, 224))


def test_avoid_nothing_in_the_way():
    assert L.avoid(TEMPLATE_AREA, []) == TEMPLATE_AREA


def test_table_page_box_by_anchor():
    assert L.table_page_box((6, 273), 73, 39, 0) == (6, 234, 79, 273)       # top-left anchor
    assert L.table_page_box((425, 246), 70, 7, 1) == (355, 239, 425, 246)   # top-right anchor
    x0, y0, x1, y1 = L.table_page_box((100, 100), 10, 10, 7)                # unknown: covers every corner
    assert (x0, y0, x1, y1) == (90, 90, 110, 110)


def test_tall_panel_puts_dimetric_in_a_column_and_fills_the_page():   # PARTNO live 2026-12-08: was 1:18
    area = (10.0, 10.0, 345.5, 224.0)
    size = (762.0, 34.9, 1676.4)
    p = L.plan_views(size, area, ["top", "front", "right", "dimetric"])
    assert p["scale"] >= 1 / 12
    boxes = L.view_boxes(size, p)
    assert boxes["dimetric"][0] > boxes["right"][2]            # beside the right view, not above it
    assert all(_inside(b, area) for b in boxes.values()) and not L.overlaps(list(boxes.values()))


def _spans(boxes, axis):
    """Merged extents of the boxes along axis 0 (x) or 1 (y), sorted: one entry per column / row."""
    spans = sorted((b[axis], b[axis + 2]) for b in boxes)
    merged = [list(spans[0])]
    for lo, hi in spans[1:]:
        if lo < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    return merged


def _even(spans, lo, hi):
    """Even spacing, or (tight page) the minimum gap between views with the group centred."""
    gaps = [spans[0][0] - lo] + [b[0] - a[1] for a, b in zip(spans, spans[1:])] + [hi - spans[-1][1]]
    even = max(gaps) - min(gaps) < 0.5
    tight = abs(gaps[0] - gaps[-1]) < 0.5 and all(abs(g - L.GAP) < 0.01 for g in gaps[1:-1])
    return even or tight, gaps


@pytest.mark.parametrize("size,area", [(NIGHTSTAND, TEMPLATE_AREA), ((762.0, 34.9, 1676.4), (10.0, 10.0, 345.5, 224.0)),
                                       ((5000, 900, 800), TEMPLATE_AREA), ((300, 300, 300), TEMPLATE_AREA)])
def test_views_are_spread_evenly_across_the_area(size, area):   # user 2026-12-08: "nice and neat"
    p = L.plan_views(size, area, ["top", "front", "right", "dimetric"])
    boxes = L.view_boxes(size, p)
    cols = _spans([boxes["front"], boxes["top"], boxes["right"]], 0)     # dimetric is nudged (own test)
    gaps = [cols[0][0] - area[0]] + [q[0] - p_[1] for p_, q in zip(cols, cols[1:])]
    assert max(gaps) - min(gaps) < 0.5 or all(abs(g - L.GAP) < 0.01 for g in gaps[1:]), gaps
    ok, gaps = _even(_spans([boxes["front"], boxes["top"]], 1), area[1], area[3])
    if not ok:      # a corner dimetric taller than the top view sets the second row's height
        assert abs(gaps[0] - gaps[1]) < 0.5 or abs(gaps[1] - L.GAP) < 0.01, gaps
    assert boxes["top"][1] - boxes["front"][3] >= L.GAP - 0.01      # never closer than the dimension room
    assert boxes["right"][0] - boxes["front"][2] >= L.GAP - 0.01


def test_views_neat_alignment():
    size = (762.0, 34.9, 1676.4)
    area = (10.0, 10.0, 345.5, 224.0)
    p = L.plan_views(size, area, ["top", "front", "right", "dimetric"])
    c = p["centers"]
    assert c["top"][0] == pytest.approx(c["front"][0]) and c["right"][1] == pytest.approx(c["front"][1])


@pytest.mark.parametrize("size,area", [(NIGHTSTAND, TEMPLATE_AREA), ((762.0, 34.9, 1676.4), (10.0, 10.0, 345.5, 224.0)),
                                       ((300, 300, 300), TEMPLATE_AREA)])
def test_dimetric_nudged_toward_top_right_corner(size, area):   # user 2026-12-08
    p = L.plan_views(size, area, ["top", "front", "right", "dimetric"])
    boxes = L.view_boxes(size, p)
    d = boxes["dimetric"]
    others = [boxes[n] for n in ("front", "top", "right")]
    assert area[2] - d[2] >= -0.01 and area[3] - d[3] >= -0.01               # still inside
    assert not L.overlaps(others + [d])
    assert area[2] - d[2] <= d[0] - max(b[2] for b in others if b[1] < d[3] and d[1] < b[3]) + 0.01
    assert area[3] - d[3] <= (d[1] - area[1]) + 0.01 or area[3] - d[3] < 1   # closer to the top than the bottom
