"""add_bar, section_body and skin_surface up to the moment Solid Edge is used: what they plan, what they refuse. Where Solid Edge would begin,
stand-ins write down what they get; a document that must not be touched says so."""
import asyncio
import contextlib
import inspect
import math

import numpy as np
import pytest

from solid_edge_mcp.se import bars, part, skin, spine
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
    monkeypatch.setattr(bars.part, "only_new", contextlib.nullcontext)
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
TUBE = {"at": [0, 70, 500], "axis": "y", "diameter": 40}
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
    (dict(path=L, size=20, round_edges=-1), "round_edges must be 0 or a radius"), (dict(path=L, size=20, round_ends=[1, 2, 3]), "one radius, or"),
    (dict(path=[[0, 0, 0], [0, 0, 5]], size=20, wall=3, round_ends=4), "too short for it"), (dict(path=FRAME, size=20, round_ends=4), "no ends to round"),
    (dict(path=L, size=20, ends=["square", TUBE], round_ends=4), "cut to fit a tube can't be rounded"), (dict(path=L, size=20, ends=TUBE), "belongs to one end"),
    (dict(path=L, size=60, ends=["square", TUBE]), "too wide for the tube.*reaches 30 mm.*only 20 mm"),
    (dict(path=L, size=[80, 10], section="rect", ends=["square", TUBE]), "too wide for the tube"),
    (dict(path=L, size=20, ends=["square", {**TUBE, "axis": "z"}]), "almost along the tube"), (dict(path=L, size=20, ends=[TUBE, "square"]), "beside the bar"),
    (dict(path=L, size=20, ends=["square", {"at": [0, 0, 500]}]), "a tube to fit is"), (dict(path=L, size=20, ends=["square", {**TUBE, "diameter": 0}]), "must be > 0"),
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


# ---- paths with rounded coordinates ----------------------------------------------------------------------------
def strap(digits, tilt=0.3, per=1.0):
    """A closed strap in a plane that leans, points on its straight runs included; its coordinates in units of `per` mm, rounded."""
    flat = [[0, 0], [150, 0], [300, 0], [300, 12], [340, 12], [340, 40], [120, 40], [120, 37], [80, 37], [80, 40], [0, 40]]
    p = np.array([[x * math.cos(0.4) - y * math.sin(0.4) * math.sin(tilt), x * math.sin(0.4) + y * math.cos(0.4) * math.sin(tilt), y * math.cos(tilt)]
                  for x, y in [*flat, flat[0]]])
    return np.round(p / per, digits).tolist()


@pytest.mark.parametrize("digits, per", [(3, 1.0), (4, 25.4), (3, 25.4)])
def test_a_flat_path_with_rounded_coordinates_is_flat(digits, per):
    n = np.cross([math.cos(0.4), math.sin(0.4), 0], [-math.sin(0.4) * math.sin(0.3), math.cos(0.4) * math.sin(0.3), math.cos(0.3)])
    how = dict(section="rect", size=[40 / per, 2 / per], bend_radius=1.4 / per, up=(np.array([-math.sin(0.4) * math.sin(0.3), math.cos(0.4) * math.sin(0.3), math.cos(0.3)])).tolist())
    pl = plan(strap(digits, per=per), f=per, **how)
    axes = np.array([r["axis"] for r in pl["runs"] if r["kind"] == "arc"])
    assert len(axes) == 10                                   # the point on the long straight run is no corner
    assert np.linalg.norm(np.cross(axes, axes[0]), axis=1).max() < 1e-7 and abs(axes[0] @ n) > 1 - 1e-5
    exact = np.delete(np.array(strap(12)[:-1]), 1, 0)
    assert np.linalg.norm(pl["p"] - exact, axis=1).max() < 0.04


def test_a_path_that_is_not_flat_stays_as_it_is():
    p = [[0, 0, 0], [400, 0, 0], [400, 300, 0.2], [0, 300, 0]]
    assert (plan(p, size=20, bend_radius=30)["p"] == np.array(p)).all()
    p = [[0, 0, 0], [400, 0, 0.004], [400, 300, 0.01], [0, 300, 0]]
    assert (plan(p, size=20, smooth=True)["p"] == np.array(p)).all()


def test_points_on_a_straight_run_are_no_corners():
    pl = plan([[0, 0, 0], [0, 0.002, 250], [0, 0, 500]], size=20, bend_radius=30)
    assert pl["straight"] and pl["fits"] == pytest.approx(math.pi * 100 * 500)
    pl = plan([[0, 0, 0], [200, 0.003, 0], [400, 0, 0], [400, 300, 0], [300, 400, 0]], size=20, bend_radius=[99, 30, 20])
    assert [r["radius"] for r in pl["runs"] if r["kind"] == "arc"] == [30, 20]
    bow = [[x, 0.00004 * x * (400 - x), 0] for x in range(0, 401, 10)]                       # each point close to its neighbours, 1.6 mm in all
    left = np.array(bow)[spine.corners_of(np.array(bow), False, 0.01)]
    assert 5 < len(left) < 41 and abs(np.interp([x for x, _, _ in bow], left[:, 0], left[:, 1]) - np.array(bow)[:, 1]).max() < 0.0101
    with pytest.raises(ValueError, match="from point 2 to 3 need"):
        plan([[0, 0, 0], [200, 0, 0], [400, 0, 0], [400, 50, 0], [0, 50, 0]], size=20, bend_radius=30)


def test_a_ring_that_starts_inside_a_straight_run_keeps_its_first_run():
    pl = plan([[200, 0, 0], [400, 0, 0], [400, 0, 300], [0, 0, 300], [0, 0, 0], [200, 0, 0]], section="rect", size=[10, 20], bend_radius=[0, 20, 30, 40, 50])
    assert pl["runs"][0]["way"].tolist() == [1, 0, 0]
    assert {tuple(p): r["radius"] for p, r in zip(np.roll(pl["p"], -1, 0).tolist(), [r for r in pl["runs"] if r["kind"] == "arc"])} == \
        {(400, 0, 0): 20, (400, 0, 300): 30, (0, 0, 300): 40, (0, 0, 0): 50}


# ---- ends: closed tubes, ends cut to a tube -----------------------------------------------------------------------
@pytest.fixture
def made(monkeypatch):
    """The calls that would go to Solid Edge, one after another: add_bar runs through."""
    calls = []
    monkeypatch.setattr(bars, "_new_name", lambda doc, name: name)
    monkeypatch.setattr(bars.part, "only_new", contextlib.nullcontext)
    monkeypatch.setattr(bars, "_all_boxes", lambda doc: {})
    for f in ("marks", "tidy"):
        monkeypatch.setattr(bars.shape_copy, f, lambda *a: None)
    monkeypatch.setattr(bars, "_same_volume", lambda doc, name, want: calls.append(("volume", want)))
    monkeypatch.setattr(bars, "close_up", lambda doc, name, b: calls.append(("skin", name, b)))
    monkeypatch.setattr(bars, "_straight", lambda doc, name, p, kinds, a, b: calls.append(("bar", name, np.array(p), kinds)))
    monkeypatch.setattr(bars, "_bent", lambda doc, name, runs, kind, a, b, radii, p, loop: calls.append(("bent", name, runs, p)))
    monkeypatch.setattr(bars, "cut_end", lambda doc, name, at, out, size, lean, more: calls.append(("cut", name, np.array(at), np.array(out), more)))
    monkeypatch.setattr(bars, "round_all", lambda doc, name, *a: calls.append(("round", name, *a)) or ([], 0))
    monkeypatch.setattr(bars.booleans, "subtract", lambda doc, names, tools, keep_tools: calls.append(("less", names[0], tools[0])))
    monkeypatch.setattr(bars, "report", lambda *a: a)
    monkeypatch.setattr(bars, "_pieces", lambda *a: [])

    def run(**how):
        calls.clear()
        bars.add_bar(None, "A", **how)
        return list(calls)
    return run


def test_a_rounded_end_closes_a_tube(made):
    bar, volume, rounds, bore, inner, less = made(path=L, size=40, wall=3, round_ends=[0, 12])
    assert volume == ("volume", pytest.approx(math.pi * 400 * 500)) and less == ("less", "A", "A BORE")
    assert bore[2][:, 2].tolist() == [-2, 497] and bore[3][0]["w"] == 34                     # open at the start, 3 mm of cap at the end
    assert rounds[3] == [0, 12] and inner[3] == [0, 9] and inner[4][1][0].tolist() == [0, 0, 497]


def test_a_tube_open_at_both_ends_as_before(made):
    bar, volume, bore, less = made(path=L, size=40, wall=3)
    assert bore[2][:, 2].tolist() == [-2, 502]


def test_a_closed_leaning_end_has_the_wall_as_its_cap(made):
    calls = made(path=leaning(20, 500), size=40, wall=3, ends="level", round_ends=[0, 2])
    cuts = [c for c in calls if c[0] == "cut"]
    assert [c[1] for c in cuts] == ["A", "A", "A BORE"]
    assert cuts[2][2][2] == pytest.approx(500 * math.cos(math.radians(20)) - 3) and cuts[2][3] == pytest.approx([0, 0, 1])
    bore = next(c for c in calls if c[:2] == ("bar", "A BORE"))[2]
    assert bore[1][2] - 17 * math.sin(math.radians(20)) > cuts[2][2][2]                      # the bore ran past the cut
    assert not any(c[:2] == ("round", "A BORE") for c in calls)                              # 2 mm outside, 3 mm of wall: sharp inside


def test_closed_ends_of_bent_and_smooth_tubes(made):
    calls = made(path=V, size=20, bend_radius=50, wall=2, round_ends=5)
    q = [c for c in calls if c[0] == "bent"][1][3]
    assert q[0] == pytest.approx([0, 0, 2]) and q[-1] == pytest.approx([298, 0, 500])
    b = [c for c in made(path=[[0, 0, 0], [100, 0, 200], [0, 0, 400]], size=20, smooth=True, wall=2, round_ends=5) if c[0] == "skin"]
    first, last = (np.array(b[1][2]["sections"][i]).mean(0) for i in (0, -1))
    assert np.linalg.norm(first) == pytest.approx(2, abs=0.01) and np.linalg.norm(last - [0, 0, 400]) == pytest.approx(2, abs=0.01)
    with pytest.raises(ValueError, match="too short for it"):
        made(path=[[0, 0, 0], [0, 0, 50], [300, 0, 50]], size=20, bend_radius=50, wall=2, round_ends=5)


@pytest.mark.parametrize("path, tube, more", [
    (L, {"at": [0, 70, 500], "axis": "y", "diameter": 40}, 0), (L, {"at": [0, 70, 540], "axis": "y", "diameter": 40}, 40),
    (L, {"at": [3, -9, 480], "axis": [0, 1, 0], "diameter": 40}, -20), (leaning(40, 500), {"at": [350, 0, 0], "axis": "z", "diameter": 40}, None),
    (V, {"at": [320, 0, 0], "axis": "z", "diameter": 40}, 20)])
def test_an_end_cut_to_a_tube(path, tube, more, made):
    calls = made(path=path, size=20, bend_radius=0 if path is not V else 50, ends=["square", tube])
    bar, rod, less = calls
    assert rod[1] == "A TUBE" and rod[3][0]["w"] == 40 and less == ("less", "A", "A TUBE")
    p = np.array(bar[2] if bar[0] == "bar" else bar[3], float)
    end, way = p[-1], (p[-1] - p[-2]) / np.linalg.norm(p[-1] - p[-2])
    axis = (rod[2][1] - rod[2][0]) / np.linalg.norm(rod[2][1] - rod[2][0])
    if more is not None:
        assert (end - np.array(path[-1])) @ way == pytest.approx(more)
    side = np.cross(way, [0.6, 0.0, 0.8] if abs(way[1]) < 0.9 else [1.0, 0, 0])
    side /= np.linalg.norm(side)
    ring = np.array([10 * (math.cos(a) * side + math.sin(a) * np.cross(way, side)) for a in np.linspace(0, 2 * math.pi, 60)])
    off = lambda x: np.linalg.norm(np.cross(x - rod[2][0], axis), axis=-1)                                           # noqa: E731
    assert off(end + ring).max() < 20                        # the bar's end face lies inside the tube
    body = np.concatenate([end + ring - s * way for s in np.linspace(0, 200, 400)])
    inside = (body[off(body) < 20] - rod[2][0]) @ axis
    assert inside.min() > 0 and inside.max() < np.linalg.norm(rod[2][1] - rod[2][0])          # the rod is long enough


def test_a_wide_rail_fits_a_tube_that_runs_along_its_width(made):
    calls = made(path=[[0, 0, 0], [500, 0, 0]], section="rect", size=[10, 80], ends=[{"at": [0, 0, 0], "axis": "z", "diameter": 30},
                                                                                     {"at": [500, 0, 0], "axis": "z", "diameter": 30}])
    assert [c[1] for c in calls] == ["A", "A TUBE", "A", "A TUBE", "A"] and np.ptp(calls[1][2], axis=0)[2] > 84


def test_edges_on_the_fitted_tube_stay_sharp(monkeypatch):
    edge = lambda *p: {"ends": (p[0], p[2]), "mid": p[1], "e": 0}                                                     # noqa: E731
    es = [edge([20, 0, -5], [20 * math.cos(0.2), 20 * math.sin(0.2), 0], [20, 0, 5]), edge([20, 5, 5], [250, 5, 5], [500, 5, 5]), edge([500, 5, 5], [500, 0, 5], [500, -5, 5])]
    todo = []
    monkeypatch.setattr(bars.dome, "_edges_now", lambda doc, name: es)
    monkeypatch.setattr(bars.dome, "_sharp", lambda e: True)
    monkeypatch.setattr(bars.shape_read, "_edge", lambda e, i: {"pts": []})
    monkeypatch.setattr(bars.dome, "round_edges", lambda doc, name, x: todo.extend(x) or ([], 0))
    bars.round_all(None, "A", 2.0, [3.0], [(np.array([500.0, 0, 0]), np.array([1.0, 0, 0]))], (), [{"base": np.zeros(3), "axis": np.array([0, 0, 1.0]), "r": 20.0}])
    assert [x[0] for x in todo] == [0.0, 2.0, 3.0]


@pytest.mark.parametrize("digits", [2, 3])
def test_bends_that_run_into_each_other_despite_rounded_points(digits):
    import math
    r, a = 60.0, math.radians(56)
    out = lambda k: [round(-r + r / math.cos(a / 2) * math.cos(a * (k + .5)), digits), round(r / math.cos(a / 2) * math.sin(a * (k + .5)), digits), 0]
    path = [[0, -20, 0], out(0), out(1), out(2)]
    end = [-r + r * math.cos(3 * a), r * math.sin(3 * a), 0]
    path.append([end[0] - 15 * math.sin(3 * a), end[1] + 15 * math.cos(3 * a), 0])
    kinds = [x["kind"] for x in spine.bends(path, r)]
    assert kinds == ["line", "arc", "arc", "arc", "line"]
    assert [s[0] for s in part._fillet_path([(q[0], q[1]) for q in path], r)[0]] == kinds
