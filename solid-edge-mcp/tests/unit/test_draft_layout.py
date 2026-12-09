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


# ---- round 2: placement of sections / details (2026-12-09) ----------------------------------------------------
AREA2 = (0.0, 0.0, 400.0, 200.0)


def test_find_spot_beside_obstacle_nearest_point():
    assert L.find_spot(AREA2, [(0.0, 0.0, 200.0, 200.0)], (100.0, 100.0), (100.0, 0.0)) == (275.0, 50.0)


def test_find_spot_none_when_full():
    assert L.find_spot(AREA2, [(0.0, 0.0, 400.0, 200.0)], (100.0, 100.0), (100.0, 0.0)) is None


def test_find_spot_keeps_gap_from_obstacles():
    c = L.find_spot(AREA2, [(0.0, 0.0, 200.0, 200.0)], (100.0, 100.0), (0.0, 0.0))
    assert c[0] - 50.0 >= 200.0 + L.GAP - 1e-9


GROUP = {"a": (100.0, 50.0, 180.0, 150.0), "b": (205.0, 50.0, 285.0, 150.0)}


def test_slide_plan_moves_group_to_nearest_edge():
    assert L.find_spot(AREA2, list(GROUP.values()), (100.0, 100.0), (0.0, 0.0)) is None
    p = L.slide_plan(AREA2, GROUP, [], (100.0, 100.0), (0.0, 0.0))
    assert (p["dx"], p["dy"]) == (-100.0, 0.0)
    assert p["center"][0] - 50.0 >= 185.0 + L.GAP - 1e-9


def test_slide_plan_none_when_even_sliding_leaves_no_room():
    assert L.slide_plan(AREA2, GROUP, [], (300.0, 100.0), (0.0, 0.0)) is None


def test_slide_plan_never_moves_group_onto_fixed():
    p = L.slide_plan(AREA2, GROUP, [(0.0, 0.0, 60.0, 200.0)], (100.0, 100.0), (0.0, 0.0))
    assert p["dx"] > 0      # left edge is blocked by the fixed box: slides right instead


def test_shrink_steps_decrease_down_to_floor():
    steps = L.shrink_steps(1 / 11, 1 / 22)
    assert steps and steps[0] < 1 / 11 and steps[-1] >= 1 / 22 - 1e-12
    assert all(a > b for a, b in zip(steps, steps[1:]))


def test_scale_group_keeps_the_gaps_between_views_and_their_alignment():
    front, top, right = (10.0, 10.0, 122.7, 212.7), (10.0, 240.0, 122.7, 282.7), (150.0, 10.0, 192.7, 212.7)
    out = L.scale_group({"front": front, "top": top, "right": right}, (10.0, 10.0), 0.5)
    f, t, r = out["front"], out["top"], out["right"]
    assert abs((r[0] - f[2]) - (150.0 - 122.7)) < 1e-9          # gap front -> right unchanged
    assert abs((t[1] - f[3]) - (240.0 - 212.7)) < 1e-9          # gap front -> top unchanged
    assert abs((t[0] + t[2]) - (f[0] + f[2])) < 1e-9            # top still centred over the front
    assert abs((r[1] + r[3]) - (f[1] + f[3])) < 1e-9            # right still level with the front
    assert f[:2] == pytest.approx((10.0, 10.0))                 # anchored at the group's corner


def test_scale_group_about_anchor_keeps_border():
    out = L.scale_group({"a": (10.0, 10.0, 122.7, 72.7)}, (10.0, 10.0), 0.5)
    w, h = out["a"][2] - out["a"][0], out["a"][3] - out["a"][1]
    assert abs(w - (100 * 0.5 + L.BORDER)) < 1e-9 and abs(h - (50 * 0.5 + L.BORDER)) < 1e-9


def test_cut_line_middle_and_offset():
    assert L.cut_line((0.0, 0.0, 100.0, 200.0), "vertical", None) == (50.0, -5.0, 50.0, 205.0)
    assert L.cut_line((0.0, 0.0, 100.0, 200.0), "horizontal", 20.0) == (-5.0, 20.0, 105.0, 20.0)


def test_cut_line_outside_outline_refused():
    with pytest.raises(ValueError, match="200"):
        L.cut_line((0.0, 0.0, 100.0, 200.0), "horizontal", 250.0)
    with pytest.raises(ValueError, match="vertical"):
        L.cut_line((0.0, 0.0, 100.0, 200.0), "diagonal", None)


# ---- plan_room: where the new view goes, and what must move first ----------------------------------------------
def test_plan_room_direct_fit_moves_nothing():
    p = L.plan_room(AREA2, {"a": ((0.0, 0.0, 100.0, 100.0), True)}, (50.0, 50.0), (0.0, 0.0))
    assert p["moves"] == {} and p["center"] is not None


def test_plan_room_slides_before_shrinking():
    views = {n: (b, True) for n, b in GROUP.items()}
    p = L.plan_room(AREA2, views, (100.0, 100.0), (0.0, 0.0))
    assert p["shrink"] == 1.0
    assert p["moves"]["a"][0] == (0.0, 50.0, 80.0, 150.0) and p["moves"]["a"][1] == 1.0


def test_plan_room_shrinks_only_rescalable_views_when_sliding_is_not_enough():
    views = {"main": ((0.0, 0.0, 312.7, 200.0), True), "detail": ((340.0, 140.0, 400.0, 200.0), False)}
    p = L.plan_room(AREA2, views, (80.0, 100.0), (200.0, 100.0), scale=0.1)
    assert p is not None and p["shrink"] < 1.0
    mb = p["moves"]["main"][0]
    assert mb[2] - mb[0] < 312.7 and p["moves"]["main"][1] == p["shrink"]
    if "detail" in p["moves"]:
        db = p["moves"]["detail"][0]
        assert abs((db[2] - db[0]) - 60.0) < 1e-9 and p["moves"]["detail"][1] == 1.0


def test_plan_room_gives_up_below_half_scale():
    views = {"main": ((0.0, 0.0, 400.0, 200.0), True)}
    assert L.plan_room(AREA2, views, (390.0, 190.0), (0.0, 0.0), scale=0.1) is None


# ---- final review fixes ----------------------------------------------------------------------------------------
def _final(views, p):
    return {n: (p["moves"][n][0] if n in p["moves"] else b) for n, (b, _) in views.items()}


def _outside(b, a):
    return max(0.0, a[0] - b[0]) + max(0.0, a[1] - b[1]) + max(0.0, b[2] - a[2]) + max(0.0, b[3] - a[3])


def test_plan_room_never_pushes_views_further_out_of_the_area():
    # 431.8 x 279.4 sheet, title block bottom-right: the area is the strip above it; the user's front view sits
    # below that strip (a normal hand layout) - sliding must not push the views up off the paper
    area = L.free_area(431.8, 279.4, [(241.8, 10, 421.8, 70)])
    views = {"front": ((15, 15, 175, 120), True), "top": ((15, 145, 175, 215), True),
             "iso": ((300, 150, 420, 265), False)}
    p = L.plan_room(area, views, (100, 100), (230, 150), scale=0.1)
    if p is not None:
        final = _final(views, p)
        for n, (b, _) in views.items():
            assert _outside(final[n], area) <= _outside(b, area) + 1e-6, (n, final[n])
            assert final[n][3] <= 279.4 and final[n][2] <= 431.8


def test_plan_room_never_returns_overlapping_views_after_a_shrink():
    views = {"A": ((0.0, 0.0, 200.0, 290.0), True), "B": ((225.0, 0.0, 300.0, 100.0), True),
             "D": ((202.0, 30.0, 223.0, 60.0), False)}
    p = L.plan_room((0.0, 0.0, 400.0, 300.0), views, (95.0, 200.0), (350.0, 150.0), scale=0.1)
    if p is not None:
        assert not L.overlaps(list(_final(views, p).values())), _final(views, p)


def test_find_spot_with_a_locked_axis_keeps_the_alignment():
    c = L.find_spot(AREA2, [(0.0, 0.0, 200.0, 200.0)], (100.0, 60.0), (300.0, 0.0), lock=("y", 101.5))
    assert c is not None and c[1] == 101.5


def test_find_spot_locked_axis_none_when_that_line_is_blocked():
    obstacles = [(0.0, 0.0, 200.0, 200.0), (230.0, 80.0, 400.0, 120.0)]
    assert L.find_spot(AREA2, obstacles, (100.0, 60.0), (300.0, 0.0), lock=("y", 100.0)) is None


def test_plan_room_lock_follows_the_source_when_it_slides():
    views = {"src": ((100.0, 50.0, 180.0, 150.0), True), "b": ((205.0, 50.0, 285.0, 150.0), True)}
    p = L.plan_room(AREA2, views, (100.0, 100.0), (0.0, 0.0), lock=("y", "src", 0.0))
    final_src = p["moves"]["src"][0] if "src" in p["moves"] else views["src"][0]
    assert p["center"][1] == (final_src[1] + final_src[3]) / 2
