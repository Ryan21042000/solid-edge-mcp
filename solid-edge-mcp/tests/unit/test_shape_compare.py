"""compare: are two bodies the same shape? Synthetic solids, flat, round and free-form (no Solid Edge)."""
import copy
import math
import time

import pytest

from solid_edge_mcp.se import nurbs as N
from solid_edge_mcp.se import shape_compare as C
from solid_edge_mcp.se import shape_geom as G
from solid_edge_mcp.se.shape_compare import compare
from test_nurbs import knots, poly_surface, quarter_cylinder
from test_shape_geom import ELL, RECT, Q, Solid

W, D, H = 565.0, 540.0, 100.0


def body(s):
    return {"faces": s.faces, "edges": s.edges, "box": s.box()}


def same(r):
    return r["bad"] == 0 and not (r["only_a"] or r["only_b"] or r["area"] or r["edges_a"] or r["edges_b"])


# ---- free-form bodies ----------------------------------------------------------------
def free(surface, up, on=lambda p: True):
    """What Solid Edge tells about a spline face: 7 x 7 points and normals, area, the surface itself."""
    u0, u1, v0, v1 = N.domain(surface)
    smp = []
    for i in range(7):
        for j in range(7):
            u, v = u0 + (u1 - u0) * i / 6, v0 + (v1 - v0) * j / 6
            n = N.normal(surface, u, v)
            smp.append((N.point(surface, u, v), n if G.dot(n, up(N.point(surface, u, v))) > 0 else [-x for x in n]))
    k, area = 16, 0.0
    for i in range(k):
        for j in range(k):
            _, pu, pv = N.derivatives(surface, u0 + (u1 - u0) * (i + .5) / k, v0 + (v1 - v0) * (j + .5) / k)[:3]
            area += math.hypot(*G.cross(pu, pv)) * (u1 - u0) * (v1 - v0) / k ** 2
    return {"samples": smp, "on": [on(p) for p, _ in smp], "nurbs": surface, "area": area, "pt": smp[24][0], "n": smp[24][1]}


def times(p, q):
    out = [0.0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        for j, b in enumerate(q):
            out[i + j] += a * b
    return out


def crown_patch(h, x=(0.0, 1.0), lo=-W / 2, hi=W / 2, spans=4, order=4, peak=0.0):
    """The top over x(u) = sum x[k] u^k: h high in the middle, 0 at the outline; peak leans it to one side."""
    a, b = 4 / W ** 2, 4 / D ** 2
    across = [(1.0 if k == 0 else 0.0) - a * c for k, c in enumerate(times(x, x))]
    if peak:
        across = times(across, [1 + peak * x[0], *(peak * c for c in x[1:])])
    z = [[(H if k == 0 else 0) + h * c, 0.0, -h * b * c] for k, c in enumerate(across)]
    return poly_surface(list(x), [0, 1], z, knots(lo, hi, order, spans), knots(-D / 2, D / 2, 4, 3), order, 4)


def cushion(patches, cuts=(), at=(0, 0, 0), nurbs=True):
    """A block with a crowned top made of one or more patches side by side (cuts = where they meet, in x)."""
    s = Solid()
    x0, x1, y0, y1 = -W / 2, W / 2, -D / 2, D / 2
    bottom = s.face("plane", (0, 0, 0), (0, 0, -1), W * D)
    sides = [s.face("plane", p, n, a) for p, n, a in (((0, y0, 50), (0, -1, 0), W * H), ((x1, 0, 50), (1, 0, 0), D * H),
                                                     ((0, y1, 50), (0, 1, 0), W * H), ((x0, 0, 50), (-1, 0, 0), D * H))]
    ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for k in range(4):
        p, q = ring[k], ring[(k + 1) % 4]
        s.edge("line", [(*p, 0), (*q, 0)], bottom, sides[k])
        s.edge("line", [(*p, 0), (*p, H)], sides[k - 1], sides[k])
    xs = [x0, *cuts, x1]
    tops = []
    for k, surface in enumerate(patches):
        lo, hi = xs[min(k, len(xs) - 2)], xs[min(k + 1, len(xs) - 1)]
        f = free(surface, lambda p: (0, 0, 1), lambda p: lo - 1e-6 <= p[0] <= hi + 1e-6)
        if not nurbs:
            f["nurbs"] = None
        tops.append(s.face("other", f.pop("pt"), f.pop("n"), f.pop("area"), **f))
        s.edge("line", [(lo, y0, H), (hi, y0, H)], sides[0], tops[-1])
        s.edge("line", [(lo, y1, H), (hi, y1, H)], sides[2], tops[-1])
    s.edge("line", [(x1, y0, H), (x1, y1, H)], sides[1], tops[-1])
    s.edge("line", [(x0, y0, H), (x0, y1, H)], sides[3], tops[0])
    for k, x in enumerate(cuts):
        pts = [N.closest(patches[k], (x, y0 + D * i / 32, H + 30 * (1 - (2 * i / 32 - 1) ** 2)))[2] for i in range(33)]
        s.edge("other", pts, tops[k], tops[k + 1])
    out = {"faces": s.faces, "edges": s.edges, "box": ([x0, y0, 0.0], [x1, y1, max(p[2] for t in tops for p, _ in t["samples"])])}
    return moved(out, None, at)


def moved(b, m, t):
    """The same body turned by the rows m and moved by t."""
    rows = m or [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    vec = lambda v: [G.dot(r, v) for r in rows]
    at = lambda p: G.add(vec(p), t)
    b = copy.deepcopy(b)
    for x in [*b["faces"], *b["edges"].values()]:
        for k in ("pt", "base", "center"):
            if k in x:
                x[k] = at(x[k])
        for k in ("n", "axis"):
            if k in x:
                x[k] = vec(x[k])
        if "pts" in x:
            x["pts"] = [at(p) for p in x["pts"]]
        if x.get("samples"):
            x["samples"] = [(at(p), vec(n)) for p, n in x["samples"]]
        if x.get("nurbs"):
            x["nurbs"] = N.transform(x["nurbs"], rows, t)
    ends = [at(p) for p in b["box"]]
    b["box"] = ([min(x) for x in zip(*ends)], [max(x) for x in zip(*ends)])
    return b


# ---- moved, turned, mirrored, changed ----------------------------------------------------
def test_same_moved_turned_mirrored():
    a = body(Solid().prism(ELL, 0, 20).hole(80, 10, 6, depth=5))
    r = compare(a, body(Solid().prism([[x + 7, y - 3] for x, y in ELL], 11, 31).hole(87, 7, 6, depth=5)))
    assert same(r) and r["plain"] and r["shift"] == pytest.approx([7, -3, 11])
    assert r["max_diff"] == 0 and r["max_at"] is None and r["matched"] == r["surfaces_a"] == r["surfaces_b"]
    r = compare(a, body(Solid().prism([[-y, x] for x, y in ELL], 0, 20).hole(-10, 80, 6, depth=5)))
    assert same(r) and not r["plain"] and r["det"] == 1
    r = compare(a, body(Solid().prism([[-x, y] for x, y in ELL][::-1], 0, 20).hole(-80, 10, 6, depth=5)))
    assert same(r) and r["det"] == -1


def test_changed_hole():
    r = compare(body(Solid().prism(ELL, 0, 20).hole(80, 10, 6)), body(Solid().prism(ELL, 0, 20).hole(80, 10, 6.5)))
    assert [s["kind"] for s in r["only_a"]] == ["cylinder"] and r["only_b"][0]["size"] == [3.25]
    assert r["only_a"][0]["off"] == pytest.approx(0.25) and r["max_diff"] == pytest.approx(0.25)
    assert len(r["edges_a"]) == len(r["edges_b"]) == 2


def test_missing_hole_is_big_but_not_absurd():
    """No twin at all: it counts with its own size at most, not with the way to the next surface."""
    big = [[0, 0], [800, 0], [800, 600], [0, 600]]
    a, b = body(Solid().prism(big, 0, 18).hole(400, 300, 5)), body(Solid().prism(big, 0, 18))
    r = compare(a, b)
    assert r["bad"] == 3 and len(r["edges_a"]) == 2 and not r["edges_b"] and 5 <= r["max_diff"] < 25
    assert r["max_at"][:2] == pytest.approx([400, 300], abs=3)
    assert compare(b, a)["bad"] == 3


def test_split_faces_are_no_difference():
    b = body(Solid().prism([[0, 0], [40, 0], [100, 0], [100, 60], [0, 60]], 0, 20))
    assert same(compare(body(Solid().prism(RECT, 0, 20)), b))


def test_one_side_moved_a_little():
    a, b = (body(Solid().prism([[0, 0], [x, 0], [x, 60], [0, 60]], 0, 20)) for x in (100, 100.05))
    r = compare(a, b)
    assert len(r["only_a"]) == len(r["only_b"]) == 1 and r["only_a"][0]["at"][0] == 100
    assert r["max_diff"] == pytest.approx(0.05) and r["max_at"][0] == pytest.approx(100, abs=0.06)
    assert same(compare(a, b, 0.1))
    a, b = (body(Solid().prism([[0, 0], [x, 0], [x, 60], [0, 60]], 0, 20)) for x in (100, 100.015))
    assert not same(compare(a, b))                          # the tolerance is meant as said, not doubled


def test_none_when_no_turn_fits_the_size():
    assert compare(body(Solid().prism(RECT, 0, 20)), body(Solid().prism([[2 * x, y] for x, y in RECT], 0, 20))) is None


# ---- same planes, trimmed another way ---------------------------------------------------
NOTCHES = [[20, 0], [100, 0], [100, 45], [80, 45], [80, 60], [0, 60], [0, 15], [20, 15]]      # two diagonal corners
OTHERS = [[0, 0], [80, 0], [80, 15], [100, 15], [100, 60], [20, 60], [20, 45], [0, 45]]       # the other diagonal


def test_same_planes_and_areas_but_the_other_corners():
    a, b = (body(Solid().prism(p, 0, 20).hole(40, 25, 8, depth=5)) for p in (NOTCHES, OTHERS))
    r = compare(a, b)
    assert r["bad"] and r["edges_a"] and r["edges_b"] and r["max_diff"] > 1
    a, b = (body(Solid().prism(p, 0, 20).hole(50, 30, 8, depth=5)) for p in (NOTCHES, OTHERS))
    r = compare(a, b)
    assert same(r) and not r["plain"] and r["det"] == -1      # the opposite hand, not the same part


def test_half_size_notch_in_the_opposite_corner():
    one, two = [[0, 0], [100, 0], [100, 30], [50, 30], [50, 60], [0, 60]], [[50, 0], [100, 0], [100, 60], [0, 60], [0, 30], [50, 30]]
    r = compare(body(Solid().prism(one, 0, 20)), body(Solid().prism(two, 0, 20)))
    assert same(r) and not r["plain"] and r["det"] == 1       # truly the same block, turned half round
    r = compare(*(body(Solid().prism(p, 0, 20).hole(75, 15, 8, depth=5)) for p in (one, two)))
    assert r["bad"]


def test_area_alone_is_reported():
    a, b = body(Solid().prism(RECT, 0, 20)), body(Solid().prism(RECT, 0, 20))
    b["faces"][1]["area"] -= 50
    r = compare(a, b)
    assert r["bad"] == 1 and [(s["area"], o["area"]) for s, o in r["area"]] == [(6000, 5950)]


# ---- free-form ---------------------------------------------------------------------------
def test_crown_a_little_higher():
    a, b = cushion([crown_patch(32.0)]), cushion([crown_patch(32.05)])
    r = compare(a, b)
    assert r["bad"] == 2 and r["max_diff"] == pytest.approx(0.05, abs=1e-6)
    assert r["max_at"] == pytest.approx([0, 0, 132], abs=0.06) and r["only_a"][0]["off"] == pytest.approx(0.05, abs=1e-6)
    r = compare(a, b, 0.1)
    assert same(r) and r["max_diff"] == pytest.approx(0.05, abs=1e-6)


@pytest.mark.parametrize("patch", [
    dict(x=(0, -1)), dict(spans=9), dict(x=(-0.0008 * W * W / 4, 1, 0.0008), order=6)], ids=["backwards", "knots", "uneven"])
def test_same_crown_stored_another_way(patch):
    r = compare(cushion([crown_patch(32.0)]), cushion([crown_patch(32.0, **patch)], at=(10, 20, 30)))
    assert same(r) and r["plain"] and r["max_diff"] < 1e-6


def test_same_crown_in_two_faces():
    one = cushion([crown_patch(32.0)])
    two = cushion([crown_patch(32.0, hi=40.0), crown_patch(32.0, lo=40.0)], cuts=[40.0])
    whole = cushion([crown_patch(32.0)] * 2, cuts=[40.0])       # both faces on one and the same surface
    whole["faces"][5]["area"] = two["faces"][5]["area"]
    whole["faces"][6]["area"] = two["faces"][6]["area"]
    three = cushion([crown_patch(32.0, hi=-90.0), crown_patch(32.0, lo=-90.0)], cuts=[-90.0])
    for a, b in ((one, two), (two, one), (one, whole), (two, three)):
        r = compare(a, b)
        assert same(r) and r["max_diff"] < 1e-6


def dense(b, n=41):
    """The many points Solid Edge gives for a comparison (shape_read._dense): two to a knot span."""
    for f in b["faces"]:
        if f.get("nurbs"):
            u0, u1, v0, v1 = N.domain(f["nurbs"])
            f["dense"] = [N.point(f["nurbs"], u0 + (u1 - u0) * i / (n - 1), v0 + (v1 - v0) * j / (n - 1))
                          for i in range(n) for j in range(n)]
    return b


def test_a_dent_between_the_sample_points():
    """A large skin is stored with many poles: one of them moved leaves all 7 x 7 sample points where they were."""
    def skin(dent=0.0):
        s = crown_patch(32.0, spans=40)
        s["poles"] = [list(p) for p in s["poles"]]
        s["poles"][2 * s["nu"] + 18][2] -= dent                 # its three neighbours along y reach 90 mm, along x 14 mm
        return s
    up = lambda p: (0, 0, 1)
    old, new = free(skin(), up), free(skin(6.0), up)
    assert max(math.dist(p, q) for (p, _), (q, _) in zip(old["samples"], new["samples"])) < 0.02
    a, b = cushion([skin()]), cushion([skin(6.0)])
    b["faces"][-1]["area"] = a["faces"][-1]["area"]
    assert same(compare(a, b, 0.05))                            # what the sample points alone say
    a, b = dense(a), dense(b)
    assert same(compare(a, copy.deepcopy(a))) and same(compare(a, dense(cushion([skin()], at=(10, 20, 30)))))
    for x, y in ((a, b), (b, a)):
        r = compare(x, y, 0.05)
        assert r["only_a"] and r["only_b"] and 1.0 < r["max_diff"] < 4.0 and H < r["max_at"][2] < H + 32


def test_a_bump_in_a_long_free_curve():
    """An outline drawn as one spline: a bump between every fourth of its points is a difference."""
    def board(bump=0.0):
        s = Solid()
        ring = [[300 * math.cos(2 * math.pi * k / 32), 200 * math.sin(2 * math.pi * k / 32)] for k in range(33)]
        ring[6] = [c * (1 + bump / 250) for c in ring[6]]
        lo, hi = s.face("plane", (0, 0, 0), (0, 0, -1), 1e5), s.face("plane", (0, 0, 30), (0, 0, 1), 1e5)
        wall = s.face("other", (300, 0, 15), (1, 0, 0), 4e4, on=[True] * 8, nurbs=None,
                      samples=[((*ring[4 * k], 15.0), (*G.unit([ring[4 * k][0] / 9, ring[4 * k][1] / 4, 0]),)) for k in range(8)])
        for z, cap in ((0.0, lo), (30.0, hi)):
            s.edge("other", [[*p, z] for p in ring], cap, wall)
        return {"faces": s.faces, "edges": s.edges, "box": ([-300.0, -200.0, 0.0], [300.0, 200.0, 30.0])}
    assert same(compare(board(), board()))
    assert not same(compare(board(), board(3.0))) and not same(compare(board(3.0), board()))


def test_leaning_crown_is_the_opposite_hand_of_its_mirror_image():
    """The outlines are the same: only the free-form surface tells which way round it is."""
    a, b = cushion([crown_patch(30.0, peak=0.001, order=5)]), cushion([crown_patch(30.0, peak=-0.001, order=5)])
    r = compare(a, b)
    assert same(r) and not r["plain"]


def test_points_outside_the_face_do_not_count():
    a, b = cushion([crown_patch(32.0)]), cushion([crown_patch(32.0)])
    p, n = a["faces"][5]["samples"][0]
    a["faces"][5]["samples"][0] = (G.add(p, (0, 0, 9)), n)
    assert not same(compare(a, b))
    a["faces"][5]["on"][0] = False
    assert same(compare(a, b))


def test_without_spline_data_nothing_is_claimed():
    a, b, c = (cushion([crown_patch(h)], nurbs=False) for h in (32.0, 32.0, 32.05))
    assert same(compare(a, b))
    r = compare(a, c)
    assert r["bad"] and r["only_a"][0]["off"] is None and r["max_diff"] is None and r["max_at"] is None


ROUNDED = [[0, 0], [100, 0], [100, 50, Q], [90, 60], [0, 60]]


def test_cylinder_stored_as_spline():
    a, b = body(Solid().prism(ROUNDED, 0, 20)), body(Solid().prism(ROUNDED, 0, 20))
    k = next(i for i, f in enumerate(b["faces"]) if f["kind"] == "cylinder")
    old = b["faces"][k]
    f = free(N.transform(quarter_cylinder(10.0, 20.0), None, (90, 50, 0)), lambda p: (p[0] - 90, p[1] - 50, 0))
    b["faces"][k] = {**f, "id": old["id"], "kind": "other", "edges": old["edges"], "area": old["area"], "sweep": 0.0}
    for x, y in ((a, b), (b, a)):
        r = compare(x, y)
        assert same(r) and r["plain"] and r["max_diff"] < 1e-6
    c = body(Solid().prism([[0, 0], [100, 0], [100, 49, Q], [89, 60], [0, 60]], 0, 20))     # r 11 instead of 10
    r = compare(b, c)
    assert r["bad"] and r["only_a"][0]["off"] == pytest.approx(math.sqrt(2) - 1, abs=0.01)


def test_other_pieces_edges_and_input_stay_out_of_it():
    a, b = body(Solid().prism(RECT, 0, 20)), body(Solid().prism(RECT, 0, 20))
    a["edges"][999] = {"id": 999, "kind": "line", "pts": [[0, 0, 0], [5, 5, 5]], "closed": False, "faces": [1, 2]}
    before = repr((a, b))
    assert same(compare(a, b)) and repr((a, b)) == before


def test_sixty_faces_in_about_a_second():
    s = Solid().prism(RECT, 0, 20)
    for i in range(9):
        for j in range(6):
            s.hole(8 + 10 * i, 8 + 8 * j, 3 + 0.1 * ((i * j) % 7))
    a = body(s)
    t = time.perf_counter()
    assert same(compare(a, moved(a, [[0, -1, 0], [1, 0, 0], [0, 0, 1]], (3, 4, 5))))
    assert time.perf_counter() - t < 2


def round_face(kind, points, **data):
    """A round face around z known by (radius, height, normal outwards, normal up) of points all around it."""
    smp = [([r * math.cos(t), r * math.sin(t), z], [a * math.cos(t), a * math.sin(t), b])
           for r, z, a, b in points for t in (0.0, 2.0, 4.0)]
    return {"kind": kind, "base": [0, 0, 0], "axis": [0, 0, 1], "samples": smp, "pt": smp[0][0], "n": smp[0][1], **data}


@pytest.mark.parametrize("face, p, distance, normal", [
    (round_face("sphere", [(10, 0, 1, 0), (0, 10, 0, 1)], r=10.0), (0, 0, 13), 3, (0, 0, 1)),
    (round_face("sphere", [(10, 0, -1, 0), (0, 10, 0, -1)], r=10.0), (6, 0, 0), 4, (-1, 0, 0)),         # hollow
    (round_face("cylinder", [(10, 0, 1, 0), (10, 9, 1, 0)], r=10.0), (0, 0, 4), 10, None),              # on the axis
    (round_face("torus", [(25, 0, 1, 0), (20, 5, 0, 1)], r=20.0, r2=5.0), (0, 20, -7), 2, (0, 0, -1)),
    (round_face("torus", [(15, 0, 1, 0), (20, 5, 0, -1)], r=20.0, r2=5.0), (20, 0, 4), 1, (0, 0, -1)),   # a groove
    (round_face("cone", [(10, 0, .8, .6), (4, 8, .8, .6)], r=10.0, r2=36.87), (15, 0, 0), 4, (.8, 0, .6)),
], ids=["sphere", "hollow", "axis", "torus", "groove", "cone"])
def test_distance_to_round_faces(face, p, distance, normal):
    d, n, foot = C._gap(C._face(face, []), p)
    assert d == pytest.approx(distance) and n == (normal and pytest.approx(normal, abs=1e-9))
    assert normal is None or math.dist(p, foot) == pytest.approx(distance)
