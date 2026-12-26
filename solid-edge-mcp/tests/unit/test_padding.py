"""Padded blocks as numbers (no Solid Edge): sizes, edges and angles against geometry worked out by hand. The crowned faces are
looked at with nurbs, never with padding's own numbers."""
import cmath
import functools
import math
import re

import pytest

from solid_edge_mcp.se import nurbs as N
from solid_edge_mcp.se import padding as P
from solid_edge_mcp.se.shape_geom import dot, sub
from test_crown import SQUARE, between, miss, spots

BOX = ((0, 0), (600, 0), (600, 550), (0, 550))
CUBE = ((0, 0), (400, 0), (400, 400), (0, 400))
ELL = ((0, 0), (600, 0), (600, 250), (250, 250), (250, 600), (0, 600))
DISC = ((0, 200, 1), (400, 200, 1))                          # two half circles
QUARTER = math.tan(math.radians(60) / 4)                     # the bulge of 60 degrees
RING = ((300, 0), (500, 0, QUARTER), (250, 250 * math.sqrt(3)), (150, 150 * math.sqrt(3), -QUARTER))    # 60 degrees of a ring


# ---- helpers ------------------------------------------------------------------------
def arc(p, q, n=24):
    """Points of the side p -> q, from the meaning of a bulge alone: the tangent of a quarter of the turn, + = counter-clockwise."""
    a, b, s = complex(*p[:2]), complex(*q[:2]), 4 * math.atan(p[2] if len(p) > 2 else 0)
    part = lambda t: cmath.exp(0.5j * s * (t - 1)) * math.sin(s * t / 2) / math.sin(s / 2) if s else t               # noqa: E731
    return [((b - a) * part(k / n) + a) for k in range(n + 1)]


def lists(x):
    return [lists(v) for v in x] if isinstance(x, tuple) else x


@functools.cache
def block(pts, height, **kw):
    """The plan, made once per input."""
    return P.plan(lists(pts), height, **{k: lists(v) for k, v in kw.items()})


def padded():
    """All faces crowned, every side another height."""
    return block(BOX, 140, dome_top=25, dome_bottom=6, dome_sides=(8, 5, 4, 3))


def ring():
    return block(RING, 120, dome_top=12, dome_bottom=5, dome_sides=(6, 10, 6, 8))


def crown(plan, on):
    return next(c for c in plan["crowns"] if c["on"] == on)


def edge(plan, on, side):
    return next(e for e in plan["edges"] if (e["on"], e["side"]) == (on, side))


def faces_at(plan, e):
    """The two faces that meet there."""
    return [(e["side"] - 1) % len(plan["outline"]), e["side"]] if e["on"] == "corner" else [e["on"], e["side"]]


def within(q, loop):
    odd = False
    for a, b in zip(loop, loop[1:] + loop[:1]):
        if (a[1] > q[1]) != (b[1] > q[1]) and q[0] < (b[0] - a[0]) * (q[1] - a[1]) / (b[1] - a[1]) + a[0]:
            odd = not odd
    return odd


def skin(plan, on, n=26):
    """Points of a crown inside the edges around it."""
    sides = range(len(plan["outline"]))
    loop = [p for i in sides for p in edge(plan, on, i)["line"][:-1]] if on in ("top", "bottom") else \
        edge(plan, "bottom", on)["line"] + edge(plan, "top", on)["line"][::-1]
    s = N.prepare(crown(plan, on)["surface"])
    loop = [N.closest(s, p)[:2] for p in loop]
    (u0, v0), (u1, v1) = (tuple(f(x) for x in zip(*loop)) for f in (min, max))
    grid = [(u0 + (u1 - u0) * (i + 0.5) / n, v0 + (v1 - v0) * (j + 0.5) / n) for i in range(n) for j in range(n)]
    return [N.point(s, *q) for q in grid if within(q, loop)]


def normal(plan, on, p):
    """Out of the block, at a point of a crowned or a level face."""
    out = next(f for f in plan["faces"] if f["on"] == on)["out"]
    if all(c["on"] != on for c in plan["crowns"]):
        return out
    s = crown(plan, on)["surface"]
    n = N.normal(s, *N.closest(s, p)[:2])
    return n if dot(n, out) > 0 else [-x for x in n]


# ---- outlines ---------------------------------------------------------------------------
def test_a_box_or_an_outline_as_given():
    assert P.outline_of([600, 550, 140], None) == ([list(p) for p in BOX], 140)
    assert P.outline_of(140, lists(BOX)) == P.outline_of([140], lists(BOX)) == (lists(BOX), 140)


@pytest.mark.parametrize("bow", [20, [20, 10, 30, 5], [0, 40, 0, 0]])
def test_sides_bowed_out_end_at_the_size(bow):
    pts, _ = P.outline_of([600, 550, 140], None, bow)
    sides = [arc(p, q) for p, q in zip(pts, pts[1:] + pts[:1])]
    front, right, back, left = (s[12] for s in sides)
    assert [front.imag, right.real, back.imag, left.real] == pytest.approx([0, 600, 550, 0])
    every = [z for s in sides for z in s]
    assert min(min(z.real, z.imag) for z in every) > -1e-9
    assert max(z.real for z in every) < 600 + 1e-9 and max(z.imag for z in every) < 550 + 1e-9


def test_sides_bowed_in_keep_the_corners():
    pts, _ = P.outline_of([600, 550, 140], None, [-20, 0, -30, -5])
    assert [p[:2] for p in pts] == lists(BOX)
    front, right, back, left = (arc(p, q)[12] for p, q in zip(pts, pts[1:] + pts[:1]))
    assert [front.imag, right.real, back.imag, left.real] == pytest.approx([20, 600, 520, 5])


def test_sides_move_in_by_their_own_depth():
    at = lambda pts, depth: [s["a"] for s in P.moved_in(lists(pts), depth)]                                         # noqa: E731
    flat = lambda ps: [x for p in ps for x in p]                                                                    # noqa: E731
    assert flat(at(BOX, [8, 6, 4, 2])) == pytest.approx([2, 8, 594, 8, 594, 546, 2, 546])
    assert at(BOX, [0, 0, 0, 0]) == list(BOX)
    half = math.sqrt(230 ** 2 - 10 ** 2)                                             # half a disc, radius 250
    assert flat(at(((0, 0), (500, 0, 1)), [10, 20])) == pytest.approx([250 - half, 10, 250 + half, 10])
    out, hollow = (math.sqrt(r * r - 5 * 5) for r in (480, 315))                     # the hollow side moves away from the axis
    assert flat(at(RING, [5, 20, 0, 15])[:2]) == pytest.approx([hollow, 5, out, 5])


# ---- the size of a block -------------------------------------------------------------------
def test_every_crown_reaches_the_full_size_and_not_more():
    b = padded()
    for on, k, way, face, dome in (("top", 2, 1, 140, 25), ("bottom", 2, -1, 0, 6), (0, 1, -1, 0, 8), (1, 0, 1, 600, 5), (2, 1, 1, 550, 4),
                                   (3, 0, -1, 0, 3)):
        c = crown(b, on)
        assert c["peak"][k] == pytest.approx(face, abs=1e-9) and miss(c, [c["peak"]]) < 1e-6
        over = [way * (p[k] - face) for p in skin(b, on)]
        assert len(over) > 500 and max(over) < 1e-6 and min(over) > -dome - 0.03
    assert b["height"] == 140 and b["wedge"] is None


def test_round_sides_bulging_and_hollow_reach_the_old_arcs():
    b = ring()
    for on, radius, way, dome in ((1, 500, 1, 10), (3, 300, -1, 8)):
        c = crown(b, on)
        assert math.hypot(*c["peak"][:2]) == pytest.approx(radius) and miss(c, [c["peak"]]) < 0.002
        over = [way * (math.hypot(*p[:2]) - radius) for p in skin(b, on)]
        assert len(over) > 500 and max(over) < 0.002 and min(over) > -dome - 0.03
        for e in ("top", "bottom"):
            assert [math.hypot(*p[:2]) for p in edge(b, e, on)["line"]] == pytest.approx([radius - way * dome] * len(edge(b, e, on)["line"]))


def test_bowed_sides_with_domes_keep_the_size():
    pts, high = P.outline_of([600, 550, 140], None, 15)
    b = P.plan(pts, high, dome_top=20, dome_sides=5)
    assert [crown(b, i)["peak"][k] for i, k in ((0, 1), (1, 0), (2, 1), (3, 0))] == pytest.approx([0, 600, 550, 0], abs=1e-6)
    every = [p for i in range(4) for p in skin(b, i, 16)]
    assert min(p[0] for p in every) > -0.002 and max(p[0] for p in every) < 600.002
    assert min(p[1] for p in every) > -0.002 and max(p[1] for p in every) < 550.002


def test_an_l_shape_with_a_dome_on_top():
    b = block(ELL, 100, dome_top=15)
    z = [p[2] for p in skin(b, "top")]
    assert crown(b, "top")["peak"][2] == pytest.approx(100) and max(z) < 100 + 1e-6 and max(z) > 99
    assert [p for e in b["edges"] if e["on"] == "top" for p in e["line"][:1]] == [[*map(float, p), 85.0] for p in ELL]
    assert [e["side"] for e in b["edges"] if e.get("inward")] == [3]


# ---- edges and angles ------------------------------------------------------------------------
@pytest.mark.parametrize("make", [padded, ring])
def test_an_edge_lies_on_both_crowns_and_turns_by_the_angle_between_them(make):
    b = make()
    assert len(b["edges"]) == 12
    for e in b["edges"]:
        line = e["line"][::max(1, len(e["line"]) // 12)] if len(e["line"]) > 2 else between(*e["line"], 12)
        one, two = faces_at(b, e)
        assert max(miss(crown(b, on), line) for on in (one, two)) < 0.025
        assert e["turn"] == pytest.approx(math.degrees(math.acos(dot(normal(b, one, e["mid"]), normal(b, two, e["mid"])))), abs=0.2)


def test_turns_with_a_known_answer():
    plain = block(CUBE, 400)
    assert [e["turn"] for e in plain["edges"]] == pytest.approx([90] * 12)
    b = block(CUBE, 400, dome_top=20, dome_bottom=20, dome_sides=20)                 # every face a crown over a square of 360
    want = 90 - 2 * math.degrees(math.atan(SQUARE * 20 / 360))
    assert [e["turn"] for e in b["edges"]] == pytest.approx([want] * 12, abs=0.1)
    assert [e["length"] for e in b["edges"]] == pytest.approx([360] * 12)
    drum = block(DISC, 100, dome_top=20)
    assert edge(drum, "top", 0)["turn"] == pytest.approx(90 - math.degrees(math.atan(2 * 20 / 200)), abs=0.05)
    assert edge(drum, "bottom", 1)["turn"] == pytest.approx(90)
    assert [e["on"] for e in drum["edges"]] == ["top", "bottom"] * 2                 # no corners on a circle


def test_a_level_crown_leaves_a_flatter_turn_at_its_edge():
    """Steeper there: over a disc the slope of a Bessel function."""
    kr = math.log(10) / 153.5 * 200
    i0 = sum((kr / 2) ** (2 * k) / math.factorial(k) ** 2 for k in range(40))
    i1 = sum((kr / 2) ** (2 * k + 1) / math.factorial(k) / math.factorial(k + 1) for k in range(40))
    slope = 20 * kr / 200 * i1 / (i0 - 1)
    assert edge(block(DISC, 100, dome_top=20, edge=153.5), "top", 0)["turn"] == pytest.approx(90 - math.degrees(math.atan(slope)), abs=0.4)


def test_how_far_a_round_reaches():
    b = block(CUBE, 400, dome_top=20, round_top=30, round_bottom=12, round_corners=(5, 10, 0, 20))
    turn = math.atan(SQUARE * 20 / 400)                                              # the top's crown at the middle of a side
    assert edge(b, "top", 2)["takes"] == pytest.approx(30 * math.tan((math.pi / 2 - turn) / 2), abs=0.03)
    assert edge(b, "bottom", 2)["takes"] == pytest.approx(12)
    assert [edge(b, "corner", i)["r"] for i in range(4)] == [5, 10, 0, 20]


# ---- a slanting top ----------------------------------------------------------------------------
@pytest.mark.parametrize("end", [90, 200])
def test_a_wedge_without_a_dome(end):
    b = block(BOX, 140, end_height=end)
    a, c, d, e = b["wedge"]
    assert b["height"] == max(140, end) and min(d[1], e[1]) > b["height"]
    slope = (end - 140) / 550
    assert [(c[1] - a[1]) / (c[0] - a[0]), a[1] - slope * a[0]] == pytest.approx([slope, 140])      # the cut's lower side: the top
    assert a[0] < 0 and c[0] > 550
    assert [p[2] for i in range(4) for p in edge(b, "top", i)["line"]] == pytest.approx([140, 140, 140, end, end, end, end, 140])
    lean = math.degrees(math.atan(slope))
    assert [edge(b, "top", i)["turn"] for i in range(4)] == pytest.approx([90 - lean, 90, 90 + lean, 90])
    assert dot(next(f for f in b["faces"] if f["on"] == "top")["out"], (0, 550, end - 140)) == pytest.approx(0)


def test_a_wedge_with_a_dome_on_its_top():
    """The crown stands square on the slanting plane."""
    b = block(BOX, 140, end_height=90, dome_top=20, dome_sides=(3, 3, 0, 0))
    up = [0, 50 / math.hypot(550, 50), 550 / math.hypot(550, 50)]
    over = lambda p: dot(sub(p, (0, 0, 140)), up)                                                                   # noqa: E731
    c = crown(b, "top")
    assert over(c["peak"]) == pytest.approx(0, abs=1e-9) and miss(c, [c["peak"]]) < 1e-6
    assert max(map(over, skin(b, "top"))) < 1e-6
    line = [p for i in range(4) for p in between(*edge(b, "top", i)["line"], 12)]
    assert [over(p) for p in line] == pytest.approx([-20] * len(line)) and miss(c, line) < 0.025
    assert max(miss(crown(b, i), between(*edge(b, "top", i)["line"], 12)) for i in (0, 1)) < 0.025
    assert b["wedge"] is None                                                        # the crown cuts the slant


# ---- ways to say the same ----------------------------------------------------------------------------
def test_a_clockwise_outline_gives_the_same_block():
    pts = ((0, 0), (600, 0, 0.1), (500, 400), (100, 400, -0.05))
    back = tuple((*pts[(i + 1) % 4][:2], -(pts[i][2] if len(pts[i]) > 2 else 0)) for i in (3, 2, 1, 0))
    one = P.plan(lists(pts), 120, dome_top=5, dome_sides=[0, 4, 0, 0], round_top=[1, 2, 3, 4])
    two = P.plan(lists(back), 120, dome_top=5, dome_sides=[0, 0, 4, 0], round_top=[4, 3, 2, 1])
    for on in ("top", "bottom"):
        for i in range(4):
            e, f = edge(one, on, i), edge(two, on, 3 - i)
            assert [*e["mid"], e["turn"], e["length"], e["r"]] == pytest.approx([*f["mid"], f["turn"], f["length"], f["r"]], abs=1e-3)
    for on in ("top", 1):
        a, b = crown(one, on), crown(two, on if on == "top" else 3 - on)
        assert a["peak"] == pytest.approx(b["peak"], abs=0.01) and a["out"] == pytest.approx(b["out"])


def test_one_value_for_all_sides_or_one_each():
    one = P.plan(lists(BOX), 140, dome_sides=6, round_corners=30, round_top=12, round_bottom=8)
    each = P.plan(lists(BOX), 140, dome_sides=[6] * 4, round_corners=[30] * 4, round_top=[12] * 4, round_bottom=(8, 8, 8, 8))
    assert one["edges"] == each["edges"] and one["faces"] == each["faces"]


def test_nothing_given_for_a_side_is_zero():
    b = P.plan(lists(BOX), 140, dome_sides=[None, 5, None, 0], round_corners=[20, None, 0, 10], round_top=None)
    assert [c["on"] for c in b["crowns"]] == [1]
    assert [edge(b, "corner", i)["r"] for i in range(4)] == [20, 0, 0, 10]


def test_faces_name_a_point_on_every_side_of_the_block():
    faces = {f["on"]: f for f in block(BOX, 140, dome_top=20)["faces"]}
    assert set(faces) == {"top", "bottom", 0, 1, 2, 3}
    assert faces["top"]["peak"] == pytest.approx([300, 275, 140], abs=0.01)
    assert faces[1]["peak"] == pytest.approx([600, 275, 60]) and faces[1]["out"] == pytest.approx([1, 0, 0])
    u, v, w = faces["bottom"]["peak"]
    assert 0 < u < 600 and 0 < v < 550 and w == 0


# ---- refusals ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("size, outline, bow, says", [
    ([600, 550], None, 0, "size must be [U, V, W], all > 0"),
    ([600, 0, 140], None, 0, "size must be [U, V, W], all > 0"),
    ([600, 550, 140], BOX, 0, "with an outline, size is one number: the height"),
    (140, BOX, 10, "bow is for a box; in an outline give the arcs themselves"),
    ([600, 550, 140], None, [1, 2, 3], "bow: one number, or four"),
    ([100, 100, 50], None, 26, "bow 26 is too much for this size")])
def test_refused_sizes(size, outline, bow, says):
    with pytest.raises(ValueError, match=re.escape(says)):
        P.outline_of(size, lists(outline), bow)


Q = math.tan(math.pi / 8)                                    # the bulge of a quarter of a circle
PILL = ((100, 0), (400, 0, 1), (400, 200), (100, 200, 1))     # all its sides run into each other
DEE = ((0, 0), (500, 0), (500, 250, Q), (250, 500, Q), (0, 250))   # a straight front, everything else one curve
SPLIT = ((0, 0), (300, 0), (600, 0), (600, 550), (0, 550))   # a point in the middle of a side


@pytest.mark.parametrize("pts, height, given, says", [
    (((0, 0), (600, 0)), 100, {}, "the outline needs at least 3 points (2 with arcs)"),
    ((*BOX, (0, 0)), 100, {}, "points 4 and 0 of the outline are the same"),
    (((0, 0), (600, 400), (600, 0), (0, 400)), 100, {}, "the outline encloses nothing"),
    (BOX, 0, {}, "the height must be > 0"),
    (BOX, 140, {"end_height": 0}, "the height must be > 0"),
    (BOX, 140, {"edge": -1.2}, "edge can't be negative"),
    (BOX, math.nan, {}, "every size must be a finite number"),
    (BOX, 140, {"dome_top": 10, "edge": 3}, "dome on the top: an edge of 3 mm is too small for a face of this size"),
    (BOX, 140, {"dome_top": -5}, "a dome can't be negative"),
    (BOX, 140, {"dome_sides": -5}, "dome_sides can't be negative"),
    (BOX, 140, {"dome_sides": (5,) * 5}, "dome_sides: give one number, or one for each of the 4 sides"),
    (BOX, 140, {"round_corners": (5,) * 3}, "round_corners: give one number, or one for each of the 4 corners"),
    (SPLIT, 140, {"dome_sides": (5, 4, 5, 5, 5)}, "sides 0 and 1 run smoothly into each other: they are one face, so give both the same number"),
    (SPLIT, 140, {"dome_sides": 5, "round_top": (3, 4, 3, 3, 3)}, "round_top: sides [0, 1] run into each other"),
    (PILL, 100, {"dome_sides": 5, "end_height": 90}, "sides that run into each other all the way round need a level top"),
    (BOX, 140, {"dome_top": 20, "edge": ((0, 20), (300, 0))}, "the profile in edge reaches 300 mm in from the edges, the middle of the face is only 275 mm"),
    (BOX, 140, {"dome_top": 20, "edge": ((0, 20), (30, 25), (60, 0))}, "the distances growing, the drops falling to 0"),
    (ELL, 140, {"dome_sides": 5}, "sides 2 and 3 meet in an inward corner: a dome on them would cut into the block"),
    (((0, 0, -0.9), (600, 0), (600, 300), (0, 300)), 100, {"dome_sides": 10}, "the domes of sides 3 and 0 are too high for the corner"),
    (((0, 0), (600, 0), (600, 20), (0, 20)), 100, {"dome_sides": (15, 0, 15, 0)}, "side 1 disappears under the domes of its neighbours"),
    (((0, 0), (100, 0, 1)), 100, {"dome_sides": (0, 48)}, "the dome of side 1 (48 mm) is too high for its radius (50.0 mm)"),
    (((0, 0), (100, 0, 1)), 100, {"dome_sides": (0, 46)}, "dome on side 1: a crown of 46 mm reaches the axis of the face"),
    (((0, 0), (600, 0), (600, 2), (2, 2), (2, 550), (0, 550)), 100, {"dome_top": 5}, "dome on the top: the outline is too narrow"),
    (BOX, 30, {"dome_top": 20, "dome_bottom": 10}, "nothing is left of the sides: at the lowest place the domes (20 + 10 mm)"),
    (BOX, 100, {"end_height": 15, "dome_top": 20}, "nothing is left of the sides"),
    (((0, 0), (10, 0), (10, 10), (0, 10)), 10, {"dome_sides": (2, 0, 0, 2)}, "at corner 0 the two faces meet without an edge"),
    (BOX, 440, {"dome_top": 60, "round_top": 300}, "radius 300 mm at the top edge of side 0 is too large for the dome beside it (60 mm on the top)"),
    (BOX, 50, {"round_top": 30, "round_bottom": 30}, "side 0 is only 50.00 mm high between its edges: the top and bottom rounds need 60.00 mm"),
    (BOX, 140, {"round_corners": 300}, "side 1 is only 550.00 mm long: its corner rounds need 600.00 mm")])
def test_refused_blocks(pts, height, given, says):
    with pytest.raises(ValueError, match=re.escape(says)):
        block(pts, height, **given)


# ---- found by trying odd shapes (2026-12-25) ------------------------------------------------------------------
def dips(plan, a, b):
    """How deep the crown on side a runs into the block, past the corner where side b takes over."""
    up, low = edge(plan, "top", a)["line"], edge(plan, "bottom", a)["line"]
    end, before = (up[-1], up[-2]) if b == a + 1 else (up[0], up[1])
    ahead, out = sub(end, before)[:2], crown(plan, b)["out"]
    s = N.prepare(crown(plan, b)["surface"])
    past = [p for p in spots(crown(plan, a), 28) if low[0][2] < p[2] < min(q[2] for q in up) and dot(sub(p[:2], end[:2]), ahead) > 0]
    return max(-dot(sub(p, N.closest(s, p)[2]), out) for p in past)


@pytest.mark.parametrize("size, outline, bow, domes, a, b", [
    (120, ((0, 0), (600, 0), (600, 400), (480, 520), (0, 520)), 0, (0, 0, 8, 8, 0), 2, 3),        # a box with one corner cut off
    ([600, 100, 120], None, [0, 25, 0, 25], (0, 5, 5, 0), 1, 2)])                                 # a long one with bowed ends
def test_a_crown_past_its_corner_stays_out_of_the_block(size, outline, bow, domes, a, b):
    plan = P.plan(*P.outline_of(size, lists(outline), bow), dome_top=20, dome_sides=domes)
    assert dips(plan, a, b) < 0.05


@pytest.mark.parametrize("pts", [
    ((0, 0), (500, 0, 0.99), (500, 300), (0, 300, 0.99)),                            # round ends, a little less than half a circle
    tuple((200 * math.cos(math.pi * k / 24), 200 * math.sin(math.pi * k / 24)) for k in range(48))])
def test_gentle_corners_are_fine_without_domes(pts):
    assert block(pts, 100)["crowns"] == []


@pytest.mark.parametrize("pts, height, given", [
    (DISC, 50, {"round_top": 30, "round_bottom": 30}),                               # 60 on a height of 50
    (((0, 0), (600, 0), (600, 100), (0, 100)), 200, {"round_top": 60}),              # 120 across a top of 100
    (ELL, 140, {"round_corners": (0, 0, 0, 400, 0, 0)})])                            # 400 in an inward corner, its sides are 350 long
def test_rounds_that_do_not_fit_are_refused(pts, height, given):
    with pytest.raises(ValueError):
        block(pts, height, **given)


@pytest.mark.parametrize("size, outline, bow", [
    ([80, 100, 50], None, [0, 50, 0, 50]),                                           # two half circles of 50 on a width of 80
    ([400, 100, 50], None, [-60, 0, -60, 0]),                                        # 60 pulled in from both sides of 100
    (100, ((0, 0), (600, 400), (600, 0), (0, 300)), 0)])
def test_sides_that_cross_are_refused(size, outline, bow):
    with pytest.raises(ValueError):
        P.plan(*P.outline_of(size, lists(outline), bow))


def test_the_limit_in_the_text_is_accepted():
    with pytest.raises(ValueError) as e:
        block(BOX, 440, dome_top=60, round_top=260)
    limit, dome = (float(re.search(rf"at most ([\d.]+) mm with this {x}", str(e.value))[1]) for x in ("dome", "radius"))
    assert block(BOX, 440, dome_top=60, round_top=limit)["edges"] and block(BOX, 440, dome_top=dome, round_top=260)["edges"]


def test_one_radius_for_all_corners_leaves_smooth_points_alone():
    b = block(SPLIT, 140, round_corners=20)
    assert [e["r"] for e in b["edges"] if e["on"] == "corner"] == [20] * 4
    with pytest.raises(ValueError, match="point 1 of the outline is no corner"):
        block(SPLIT, 140, round_corners=(20,) * 5)


# ---- sides that run into each other: one crown ----------------------------------------------------------------
def on_surface(plan, on, n=60):
    s = crown(plan, on)["surface"]
    u0, u1, v0, v1 = N.domain(s)
    return [N.point(s, u0 + (u1 - u0) * i / n, v0 + (v1 - v0) * j / 16) for i in range(n + 1) for j in range(17)]


def test_a_wall_all_the_way_round_is_the_same_parabola_everywhere():
    plan = block(PILL, 100, dome_sides=6)
    assert [c["sides"] for c in plan["crowns"]] == [[0, 1, 2, 3]] and not [e for e in plan["edges"] if e["on"] == "corner"]
    seen = 0                                                 # (every height of the wall)
    for x, y, z in on_surface(plan, 0):
        if 0 <= z <= 100:
            seen += 1
            far = math.dist((x, y), (min(max(x, 100), 400), 100))                            # a pill = 100 around a line
            assert far == pytest.approx(100 - 6 * ((z - 50) / 50) ** 2, abs=0.01)
    assert seen > 500 and N.closed(crown(plan, 0)["surface"])[0]


def test_a_smooth_wall_ends_at_its_corners():
    plan = block(DEE, 100, dome_sides=(0, 6, 6, 6, 6), dome_top=10)
    c = crown(plan, 1)
    assert c["sides"] == [1, 2, 3, 4] and sorted(e["side"] for e in plan["edges"] if e["on"] == "corner") == [0, 1]
    s = N.prepare(c["surface"])
    for e in plan["edges"]:                                  # it runs through every edge around it
        if e["side"] in c["sides"] or e["on"] == "corner":
            assert max(N.closest(s, p)[3] for p in e["line"]) < 0.01
    for f in plan["faces"]:
        if f["on"] in c["sides"]:
            x, y, z = f["peak"]
            out = 250 - math.dist((x, y), (250, 250)) if y > 250 else min(x, 500 - x)
            assert -1e-3 < out < 2.5 and N.closest(s, f["peak"])[3] < 0.01                   # near the old outline, on the crown
    assert min(250 - math.dist(q[:2], (250, 250)) for q in on_surface(plan, 1) if q[1] > 250) == pytest.approx(0, abs=0.05)


def test_the_direction_of_a_smooth_wall_is_out_of_the_block():
    for pts in (PILL, tuple((x, y, *(-b for b in rest)) for (x, y, *_), rest in zip(PILL[::-1], [PILL[i][2:] for i in (2, 1, 0, 3)]))):
        c = crown(block(pts, 100, dome_sides=6), 0)
        s = c["surface"]
        u0, u1, v0, v1 = N.domain(s)
        x, y, _ = N.point(s, (u0 + u1) / 2, (v0 + v1) / 2)
        away = (x - min(max(x, 100), 400), y - 100, 0)
        assert dot(c["out"], away) == pytest.approx(100, abs=0.1)


# ---- a profile of its own ----------------------------------------------------------------------------------------
STEEP = ((0, 38), (10, 26), (25, 17), (50, 9), (90, 2.5), (127, 0))


def drop_at(plan, x, y, top):
    """The crown on a level top is a height field: x and y run straight with u and v."""
    s = crown(plan, "top")["surface"]
    u0, u1, v0, v1 = N.domain(s)
    o, a, b = N.point(s, u0, v0), N.point(s, u1, v0), N.point(s, u0, v1)
    k, m = ((x - o[0]) * (p[0] - o[0]) + (y - o[1]) * (p[1] - o[1]) for p in (a, b))
    return top - N.point(s, u0 + (u1 - u0) * k / math.dist(o[:2], a[:2]) ** 2, v0 + (v1 - v0) * m / math.dist(o[:2], b[:2]) ** 2)[2]


@pytest.mark.parametrize("scale", [1, 0.5])
def test_the_top_falls_as_the_profile_says(scale):
    plan = block(((0, 0), (1500, 0), (1500, 430), (0, 430)), 90, dome_top=38 * scale, edge=STEEP)
    for d, want in (*STEEP, (200, 0)):
        for y in (d, 430 - d):
            assert drop_at(plan, 750, y, 90) == pytest.approx(want * scale, abs=0.03)
    ys = [drop_at(plan, 750, y, 90) for y in range(0, 216, 3)]
    assert all(a >= b - 0.02 for a, b in zip(ys, ys[1:]))    # never up again
    assert max(crown(plan, "top")["surface"][k] for k in ("nu", "nv")) <= 240


def test_a_profile_on_the_sides_shrinks_to_their_height():
    plan = block(BOX, 90, dome_sides=(5, 0, 0, 0), edge=((0, 4), (20, 2), (60, 0)))
    s = N.prepare(crown(plan, 0)["surface"])
    for z, d in ((45, 0), (15, 2.5), (75, 2.5)):             # 60 mm in is now the middle, 45 mm in, so 20 mm is 15 mm
        assert N.closest(s, (300, d, z))[3] < 0.06
    assert max(N.closest(s, p)[3] for p in edge(plan, "top", 0)["line"]) < 0.02


def test_a_side_taken_by_its_round_is_not_looked_at():
    box = [[0, 0], [500, 0], [500, 400], [0, 400]]
    faces = {f["on"]: f for f in P.plan(box, 60, dome_top=30, edge=100, round_top=20)["faces"]}
    assert all(faces[i].get("rounded_away") for i in range(4)) and "rounded_away" not in faces["top"]
    assert not any(f.get("rounded_away") for f in P.plan(box, 100, dome_top=10, round_top=10)["faces"])


def test_a_cut_shows_in_the_volume_either_way():
    """Body.Volume may read MORE after a cut on a crowned body: any change means that the cut worked."""
    from types import SimpleNamespace as NS

    from solid_edge_mcp.se import dome
    body = lambda v: NS(Body=NS(Volume=v))                                                                          # noqa: E731
    assert dome.untouched(body(0.25), 0.25)
    assert not dome.untouched(body(0.2501), 0.25) and not dome.untouched(body(0.2499), 0.25)
