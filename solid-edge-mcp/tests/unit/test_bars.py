"""add_bar, section_body and skin_surface up to the moment Solid Edge is used: what they plan, what they refuse. Where Solid Edge would begin,
stand-ins write down what they get; a document that must not be touched says so."""
import asyncio
import inspect
import math

import numpy as np
import pytest

from solid_edge_mcp.se import bars, skin, spine
from solid_edge_mcp.se import surfacing as sf
from solid_edge_mcp.tools import bars as tools

L, V = [[0, 0, 0], [0, 0, 500]], [[0, 0, 0], [0, 0, 500], [300, 0, 500]]
FRAME = [[0, 0, 0], [400, 0, 0], [400, 300, 0], [0, 300, 0], [0, 0, 0]]
nan = float("nan")


class Untouched:
    """A document nobody may use yet."""
    def __getattr__(self, name):
        raise AssertionError(f"Solid Edge was used: {name}")


@pytest.fixture
def reached(monkeypatch):
    """What arrives where Solid Edge would begin: {"skins": skin.body, "straight": [sections], "bent": [runs]}."""
    got = {}
    monkeypatch.setattr(bars, "_new_name", lambda doc, name: name)
    monkeypatch.setattr(bars, "close_up", lambda doc, name, b: got.update(skins=b))
    monkeypatch.setattr(bars, "_straight", lambda doc, name, p, kinds, a, b: got.update(straight=kinds, p=p, a=a, b=b))
    monkeypatch.setattr(bars, "_bent", lambda doc, name, runs, *rest: got.update(bent=runs))
    return got


def plan(path, size=None, sizes=None, section="round", turn=0.0, smooth=False, bend_radius=0.0, up=None, ends="square", wall=0.0, f=1.0):
    return bars._plan(path, size, sizes, section, turn, smooth, bend_radius, up, ends, wall, f)


def build(path, less=0.0, **how):
    pl = plan(path, **how)
    return bars._build(Untouched(), "A", pl, less, [e["more"] for e in pl["ends"]])


def leaning(deg, length):
    return [[0, 0, 0], [length * math.sin(math.radians(deg)), 0, length * math.cos(math.radians(deg))]]


def box(w, z, turn=0):
    return [[w / math.sqrt(2) * math.cos(a), w / math.sqrt(2) * math.sin(a), z] for a in (math.radians(turn + 45 + 90 * k) for k in range(4))]


# ---- add_bar: the volume it expects --------------------------------------------------------
@pytest.mark.parametrize("name, how, want", [
    ("round", dict(path=L, size=20), math.pi * 100 * 500),
    ("flat", dict(path=L, size=[20, 30], section="rect"), 300000),
    ("inches", dict(path=[[0, 0, 0], [0, 0, 20]], size=0.5, section="rect", f=25.4), 0.25 * 20 * 25.4 ** 3),
    ("cone", dict(path=L, sizes=[40, 25]), math.pi * 500 / 12 * (1600 + 1000 + 625)),
    ("tapers in both ways at once", dict(path=L, sizes=[[40, 10], [20, 30]], section="rect"), 500 / 6 * (400 + 4 * 30 * 20 + 600)),
    ("one bend", dict(path=V, size=20, bend_radius=50), math.pi * 100 * (800 - 100 + 25 * math.pi)),
    ("one mitre", dict(path=V, size=20), math.pi * 100 * 800),
    ("mitred frame", dict(path=FRAME, size=[20, 10], section="rect"), 200 * 1400),
    ("the same size given for every point", dict(path=V, sizes=[20, 20, 20]), math.pi * 100 * 800)])
def test_the_volume_a_bar_must_have(name, how, want):
    assert plan(**how)["fits"] == pytest.approx(want)


def test_a_path_that_comes_back_to_its_start_is_a_ring():
    pl = plan(FRAME, size=20, bend_radius=50, ends=None)
    assert pl["loop"] and len(pl["p"]) == 4 and pl["ends"] == [] and [r["kind"] for r in pl["runs"]] == ["line", "arc"] * 4


# ---- its ends --------------------------------------------------------------------------------
@pytest.mark.parametrize("deg, how", [
    (12, dict(size=40)), (30, dict(size=[60, 20], section="rect", up="y")), (12, dict(sizes=[40, 25])),
    (25, dict(sizes=[250, 60])), (30, dict(sizes=[60, 6])), (30, dict(sizes=[[60, 20], [6, 20]], section="rect", up="y")), (35, dict(sizes=[20, 200]))])
def test_a_leaning_bar_runs_on_far_enough_for_its_level_ends(deg, how, reached):
    """Every point of the run-on end lies past the plane of the cut, and the section went on growing or shrinking on the way."""
    path = leaning(deg, 650 if deg < 30 else 300)
    build(path, ends="level", **how)
    kinds, a, b = reached["straight"], reached["a"], reached["b"]
    kinds = kinds if len(kinds) > 1 else kinds * 2
    for k, q, z, way in ((kinds[0], reached["p"][0], 0, -1), (kinds[-1], reached["p"][1], path[1][2], 1)):
        pts = k.get("pts") or [[k["w"] / 2 * math.cos(t), k["w"] / 2 * math.sin(t)] for t in np.linspace(0, 6.28, 90)]
        assert min(way * ((q + x * a + y * b)[2] - z) for x, y in pts) >= 0
        assert np.linalg.norm(q - path[0]) + np.linalg.norm(q - path[1]) > math.dist(*path)


def test_the_ends_look_out_of_the_bar_whatever_the_sign():
    for ends in ("level", "z", "-z", [0, 0, 3], ["-z", "z"]):
        first, last = plan(leaning(10, 500), size=20, ends=ends)["ends"]
        assert first["out"][2] == pytest.approx(-1) and last["out"][2] == pytest.approx(1)
    one, two = plan(leaning(10, 500), size=20, ends=["level", "square"])["ends"]
    assert one["more"] > 1 and two["more"] == 0


# ---- how it is made ---------------------------------------------------------------------------------
@pytest.mark.parametrize("name, how, route", [
    ("round", dict(path=L, size=20), "straight"), ("cone", dict(path=L, sizes=[20, 30]), "straight"),
    ("twisted", dict(path=L, size=[20, 30], section="rect", turn=[0, 90]), "skins"), ("smooth", dict(path=V, size=20, smooth=True), "skins"),
    ("bent", dict(path=V, size=20, bend_radius=50), "bent"), ("oval to round", dict(path=L, sizes=[[30, 40], 20]), "skins"),
    ("round to oval", dict(path=L, sizes=[20, [30, 40]]), "skins")])
def test_which_way_a_bar_is_made(name, how, route, reached):
    build(**how)
    assert route in reached
    pl = plan(**how)
    if route == "skins" and pl["fits"]:
        assert skin.volume(reached["skins"]) == pytest.approx(pl["fits"], rel=2e-5)


def test_the_hollow_is_smaller_by_the_wall_all_around(reached):
    build(L, less=3.0, sizes=[[40, 30], [20, 26]], section="rect", wall=3.0)
    assert [np.ptp(k["pts"], axis=0).tolist() for k in reached["straight"]] == [[34, 24], [14, 20]]


def test_outlines_whose_arcs_grow_from_section_to_section(reached):
    """Bulge 0.3 to 0.5, and a straight side that becomes an arc."""
    build(L, section=[[[0, 0], [10, 0, 0.3], [10, 10]], [[0, 0], [20, 0, 0.5], [20, 20]]])
    small, large = (10 * 10 / 2, 20 * 20 / 2)
    v = skin.volume(reached["skins"])
    seg = lambda c, k: (c / 2 * (1 + k * k) / (2 * k)) ** 2 * (4 * math.atan(k) - math.sin(4 * math.atan(k))) / 2       # noqa: E731
    ends = small + seg(10, 0.3), large + seg(20, 0.5)
    assert 500 * ends[0] < v < 500 * ends[1] and v == pytest.approx(500 / 3 * (ends[0] + ends[1] + math.sqrt(ends[0] * ends[1])), rel=0.02)
    build(L, section=[[[-10, -10], [10, -10], [10, 10], [-10, 10]], [[-10, -10], [10, -10, 0.4], [10, 10], [-10, 10]]])
    assert skin.volume(reached["skins"]) == pytest.approx(500 * (400 + seg(20, 0.4) / 2), rel=1e-3)


@pytest.mark.parametrize("last", [360, -720, 0])
def test_a_ring_may_be_twisted_by_full_turns(last, reached):
    """The outline's first corner goes round the path that often on one way around the ring."""
    circle = [[100 * math.cos(math.pi * k / 4), 100 * math.sin(math.pi * k / 4), 0.0] for k in range(8)] + [[100.0, 0.0, 0.0]]
    build(circle, size=[20, 10], section="rect", smooth=True, turn=[last * k / 8 for k in range(9)])
    v = np.linspace(0, 1, 721)
    x, y, z = skin.sampled(reached["skins"]["sides"][0], [0.0], v)[:, 0].T
    angle = np.unwrap(np.arctan2(z, np.hypot(x, y) - 100))
    assert math.degrees(angle[-1] - angle[0]) == pytest.approx(-last, abs=0.5)
    assert skin.volume(reached["skins"]) == pytest.approx(200 * 200 * math.pi, rel=2e-3)


def test_a_section_in_a_sketch_plane_lands_where_it_belongs():
    """An outline with an arc, drawn in axes turned and mirrored against right and up: the same points in space, arcs on the same side."""
    a, b = np.array([0.6, 0.8, 0]), np.array([0, 0, 1.0])
    shape = {"kind": "outline", "pts": [[0, 0], [30, 0, 0.5], [30, 20], [0, 20]]}
    for ex, ey in ((a, b), (b, a), (-a, b), (0.8 * a + 0.6 * b, -0.6 * a + 0.8 * b)):
        pts = bars._sketch(None, "P", shape, ex, ey, a, b)
        for p, q in zip(pts, shape["pts"]):
            assert p[0] * ex + p[1] * ey == pytest.approx(q[0] * a + q[1] * b)
        middle = spine.outline(pts)[0]
        assert (middle @ np.array([ex, ey]) @ a).max() == pytest.approx(35, abs=0.05)        # 20 / 2 x bulge past the side


# ---- what add_bar refuses, before Solid Edge is used ------------------------------------------------------
BENT = [[-20, 0], [0, 5], [20, 0], [0, 0]]


@pytest.mark.parametrize("how, says", [
    (dict(path=None, size=20), "2 or more points"), (dict(path=[[0, 0], [1, 0]], size=20), r"points \[x, y, z\]"),
    (dict(path=[[0, 0, 0], [1000, 0, 0], [1000.0002, 0.0002, 0], [2000, 0, 0]], size=20, smooth=True), "points 1 and 2 of the path are the same"),
    (dict(path=[[0, 0, 0], [0, nan, 10]], size=20), "path: every number must be finite"),
    (dict(path=L), "give size"), (dict(path=L, size=20, sizes=[20, 20]), "give size"),
    (dict(path=L, size=0), "must be > 0"), (dict(path=L, size=-3), "must be > 0"), (dict(path=L, size=nan), "size: every number"),
    (dict(path=L, size=[10, 20, 30], section="rect"), r"one number .* or \[width, height\]"), (dict(path=L, sizes=[20]), "one for each of the 2 points"),
    (dict(path=L, size=20, section="square"), "section must be"), (dict(path=L, section=None), "section must be"), (dict(path=L, section=[]), "section must be"),
    (dict(path=L, size=20, section=BENT), "has its size already"),
    (dict(path=L, section=[[0, 0], [10, 10], [10, 0], [0, 10]]), "cross each other"), (dict(path=L, section=[[0, 0], [10, 0], [20, 0]]), "encloses nothing"),
    (dict(path=L, section=[BENT, BENT[:3]]), r"same number of points.*got \[4, 3\]"),
    (dict(path=L, size=20, turn=[0, 1, 2]), "turn: one number"), (dict(path=V, sizes=[20, 30, 40]), "needs a straight bar or smooth=true"),
    (dict(path=V, size=20, bend_radius=5), "bend_radius 5 mm is too small: the section reaches 10 mm"),
    (dict(path=V, size=20, bend_radius=-50), "can't be negative"), (dict(path=V, size=20, bend_radius=301), "a smaller bend_radius"),
    (dict(path=V, size=20, bend_radius=50, smooth=True), "give one of them"),
    (dict(path=L, size=20, wall=10), "thinner than half"), (dict(path=L, size=20, wall=-3), "can't be negative"),
    (dict(path=L, size=20, round_edges=-1), "round_edges must be 0 or a radius"), (dict(path=L, size=20, wall=3, round_ends=1), "doesn't go with wall"),
    (dict(path=leaning(85, 500), size=20, ends="level"), "almost along the bar"), (dict(path=L, size=20, ends="flat"), "direction must be"),
    (dict(path=FRAME, size=20, ends="level"), "no ends"),
    (dict(path=FRAME, sizes=[20, 30, 20, 30, 25], smooth=True), "same as the first"),
    (dict(path=FRAME, size=[20, 10], section="rect", smooth=True, turn=[0, 45, 90, 135, 180]), "or full turns"),
    (dict(path=[[0, 0, 0], [400, 0, 0], [400, 300, 100], [0, 300, 0], [0, 0, 0]], size=[20, 10], section="rect"), "leaves its plane.*9.0 deg"),
    (dict(path=[[0, 0, 0], [200, 0, 0], [0, 0, 0]], size=20, smooth=True), "turns straight back near"),
    (dict(path=L, size=20, units="cm"), "units must be")])
def test_add_bar_says_what_is_wrong_before_solid_edge_is_used(how, says, reached):
    with pytest.raises(ValueError, match=says):
        bars.add_bar(Untouched(), "A", **how)
    assert not reached


def test_a_bend_a_little_wider_than_the_section_is_fine():
    assert plan(V, size=20, bend_radius=10.1)["fits"] > 0
    assert plan(V, size=[8, 40], section="rect", up="y", bend_radius=5)["fits"] > 0          # 4 mm towards the inside


@pytest.mark.parametrize("path, size", [
    ([[0, 0, 0], [200, 0, 0], [250, 80, 0], [200, 160, 0], [150, 80, 0], [200, 0, 5], [400, 0, 5]], 20),
    ([[100 * math.cos(a), 100 * math.sin(a), 18 * a / 2 / math.pi] for a in np.linspace(0, 4 * math.pi, 33)], 20)])
def test_a_bar_that_runs_through_itself_is_refused(path, size, reached):
    """A loop in a line, a coil 18 mm per turn from a rod of 20."""
    with pytest.raises(ValueError, match="runs through itself near"):
        build([list(p) for p in path], size=size, smooth=True)
    assert not reached


@pytest.mark.parametrize("path, size", [
    ([[100 * math.cos(a), 100 * math.sin(a), 21 * a / 2 / math.pi] for a in np.linspace(0, 4 * math.pi, 33)], 20),
    ([[0, 0, 0], [100, 50, 0], [200, -50, 0], [300, 0, 0]], 60), ([[0, 0, 0], [200, 0, 0], [210, 10, 0], [200, 20, 0], [0, 20, 0]], 8),
    ([[100 * math.cos(a), 100 * math.sin(a), 0] for a in np.linspace(0, 2 * math.pi, 13)], 190)])
def test_a_bar_that_only_comes_close_to_itself_is_made(path, size, reached):
    build([list(p) for p in path], size=size, smooth=True)
    assert "skins" in reached


def test_a_bar_that_winds_too_much_for_solid_edge_is_refused(reached):
    with pytest.raises(ValueError, match="winds too much for one piece.*two or more bars"):
        build([[25 * k, 30 * math.sin(math.pi * k / 4), 0] for k in range(81)], size=12, smooth=True)


# ---- section_body --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("sections, how, says", [
    ([box(50, 0)], {}, "2 or more closed outlines"), (None, {}, "2 or more closed outlines"), ([[[0, 0]] * 4] * 2, {}, r"points \[x, y, z\]"),
    ([box(50, 0), box(50, 90)[:3]], {}, r"got \[4, 3\]"), ([box(50, 0), box(nan, 90)], {}, "finite number"),
    ([box(50, 0), box(50, 90)], {"corners": [1, 2, 3, 4]}, r"corners \[4\]: .* 0 \.\.\. 3"), ([box(50, 0), box(50, 90)], {"corners": [2]}, "one corner"),
    ([box(50, 0), box(50, 90)[::-1]], {}, "folds over itself"), ([box(50, 0), box(50, 90)], {"round_ends": -2}, "round_ends must be"),
    ([[[x, 0, z] for x in (0, 10, 20, 30)] for z in (0, 90)], {}, "enclose nothing"), ([box(50, 0), box(50, 90)], {"units": "cm"}, "units must be")])
def test_section_body_says_what_is_wrong_before_solid_edge_is_used(sections, how, says, reached):
    with pytest.raises(ValueError, match=says):
        bars.section_body(Untouched(), "A", sections, **how)
    assert not reached


@pytest.mark.parametrize("name, how, sides, want", [
    ("mm", {}, 4, 250000), ("inches", {"units": "in"}, 4, 250000 * 25.4 ** 3), ("smooth", {"corners": []}, 1, None)])
def test_section_body_makes_what_the_sections_say(name, how, sides, want, reached, monkeypatch):
    monkeypatch.setattr(bars, "_all_boxes", lambda doc: {})
    monkeypatch.setattr(bars, "_same_volume", lambda doc, name, v: reached.update(volume=v))
    monkeypatch.setattr(bars, "report", lambda *a: "done")
    monkeypatch.setattr(bars, "_pieces", lambda *a: [])
    assert bars.section_body(Untouched(), "A", [box(50, 0) + box(50, 0)[:1], box(50, 100)], **how) == "done"        # a closing point may be there
    assert len(reached["skins"]["sides"]) == sides and (want is None or reached["volume"] == pytest.approx(want))


def test_the_first_section_once_more_at_the_end_makes_a_ring(reached, monkeypatch):
    monkeypatch.setattr(bars, "_all_boxes", lambda doc: {})
    monkeypatch.setattr(bars, "_same_volume", lambda doc, name, v: reached.update(volume=v))
    monkeypatch.setattr(bars, "report", lambda *a: "done")
    monkeypatch.setattr(bars, "_pieces", lambda *a: [])
    ring = [[[(100 + x) * math.cos(t), (100 + x) * math.sin(t), z] for x, z in ((-10, -5), (10, -5), (10, 5), (-10, 5))]
            for t in (math.pi / 6 * k for k in range(13))]
    bars.section_body(Untouched(), "A", ring)
    assert reached["skins"]["caps"] == [] and reached["volume"] == pytest.approx(200 * 200 * math.pi, rel=1e-3)


# ---- the tools hand everything on ------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["add_bar", "section_body"])
def test_the_tool_has_the_arguments_of_the_operation(name):
    tool, op = (inspect.signature(getattr(m, name)).parameters for m in (tools, bars))
    assert list(tool)[1:] == list(op)[1:]
    assert {k: p.default for k, p in list(tool.items())[2:]} == {k: p.default for k, p in list(op.items())[2:]}


# ---- skin_surface -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("args", [
    {"sections": [[[0, 0], [1, 1]], [[0, 0, 9], [1, 1, 9]]]}, {"sections": [[[0, 0, 0], [1, 1, 0]]]}, {"sections": [], "units": "cm"},
    {"sections": [[[0, 0, 0], [9, 0, 0]], [[0, 0, 9], [9, 0, 9]]], "guides": [[[0, 0, 0], [0, 0, 9]]]}])
def test_skin_surface_refuses_before_solid_edge_is_used(args, monkeypatch):
    from solid_edge_mcp import app
    from solid_edge_mcp.tools import surfacing

    class Worker:
        async def run(self, fn, retry_busy=True):
            raise AssertionError("Solid Edge was used")
    monkeypatch.setattr(app, "worker", Worker())
    with pytest.raises(ValueError):
        asyncio.run(surfacing.skin_surface("P", **args))


def test_guides_are_not_drawn_for_sections_that_are_refused():
    drawn = []

    class Curves:
        def AddEx(self, n, *rest):
            drawn.append(n)
            return self

        def Edges(self, kind):
            return self

    class Doc:
        class Constructions:
            Count, KeyPointCurves = 0, Curves()
    with pytest.raises(ValueError, match="must share coordinate y"):
        sf.skin_surface(Doc(), [("front", [[0, 0, 0], [0.1, 0.02, 0]]), ("front", [[0, 0.5, 0], [0.1, 0.5, 0]])], [[[0, 0, 0], [0, 0.5, 0]]])
    assert drawn == []
