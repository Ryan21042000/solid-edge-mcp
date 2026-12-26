"""add_seam without Solid Edge: the line on the triangles of a ball, a pillow and a box, and what the tool refuses or tries again in pieces."""
import math

import numpy as np
import pytest

from solid_edge_mcp.se import bars, mesh_copy, seams, spine


def ball(r=200.0, squash=1.0, n=72):
    u, v = np.meshgrid(np.linspace(0, 2 * math.pi, n + 1), np.linspace(0, math.pi, n // 2 + 1), indexing="ij")
    p = np.stack([r * np.cos(u) * np.sin(v), r * np.sin(u) * np.sin(v), squash * r * np.cos(v)], -1)
    a, b, c, d = p[:-1, :-1], p[1:, :-1], p[1:, 1:], p[:-1, 1:]
    t = np.concatenate([np.stack([a, d, c], 2).reshape(-1, 3, 3), np.stack([a, c, b], 2).reshape(-1, 3, 3)])
    return t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-6]


def radii(p):
    a, b, c = np.roll(p, 1, 0), p, np.roll(p, -1, 0)
    x = [np.linalg.norm(q, axis=1) for q in (b - a, c - b, c - a)]
    return x[0] * x[1] * x[2] / np.maximum(2 * np.linalg.norm(np.cross(b - a, c - a), axis=1), 1e-9)


BALL = ball()


def test_all_around_where_a_plane_cuts_and_only_the_nearest_outline():
    (p, closed), = seams.rings(BALL, "top", 50)
    assert closed and seams._long(p, closed) == pytest.approx(2 * math.pi * math.sqrt(200 ** 2 - 50 ** 2), rel=2e-3)
    two = np.concatenate([BALL, BALL + [1000, 0, 0]])
    assert len(seams.rings(two, "top", 50)) == 2
    (p, _), = seams.rings(two, "top", 50, near=np.array([900.0, 0, 50]))
    assert p[:, 0].min() > 700
    with pytest.raises(ValueError, match="from -200.0 to 200.0 mm"):
        seams.rings(BALL, "top", 300)


def test_points_beside_the_body_are_laid_onto_it():
    a = np.linspace(0, 2 * math.pi, 9)[:-1]
    given = 1.04 * np.stack([190 * np.cos(a), 190 * np.sin(a), np.full(8, math.sqrt(200 ** 2 - 190 ** 2))], 1)      # 8 mm off the ball
    on, n = seams.laid(mesh_copy.closest(seams._spaced(given, True), BALL)[0], True, BALL, 4.0)
    assert mesh_copy.distances(on, BALL).max() < 1e-6
    assert np.allclose(np.einsum("ij,ij->i", n, on) / np.linalg.norm(on, axis=1), 1, atol=2e-3)
    assert np.linalg.norm(np.diff(on, axis=0), axis=1).max() < 1.2 * seams.STEP


def test_the_line_runs_over_a_groove_not_into_it():
    """[LIVE 2026-12-26] A cord across an earlier seam dipped into the groove, and its bar folded over itself."""
    x = np.unique(np.concatenate([np.linspace(-150, 150, 61), np.linspace(-1, 1, 9)]))
    z = np.where(np.abs(x) < 1, -np.sqrt(np.maximum(0, 1 - x ** 2)), 0)
    p, q = np.stack([x, 0 * x - 50, z], 1), np.stack([x, 0 * x + 50, z], 1)
    tris = np.concatenate([np.stack([p[:-1], p[1:], q[1:]], 1), np.stack([p[:-1], q[1:], q[:-1]], 1)])
    on, _ = seams.laid(np.array([[-101.0, 0, 0], [101, 0, 0]]), False, tris, 12.0)
    assert on[:, 2].min() > -0.5
    q, _ = seams.curve(on, False, tris, 6.0)
    f = spine.Path(q, False)(np.linspace(0, 1, 300))[0]
    assert radii(f)[2:-2].min() > 6


def test_two_lines_run_side_by_side_at_an_even_distance():
    (p, closed), = seams.rings(BALL, "top", 50)
    on, n = seams.laid(p, closed, BALL, 4.0)
    a, b = (seams.beside(on, n, closed, s, BALL, 4.0) for s in (3.5, -3.5))
    d = np.linalg.norm(a[:, None] - b[None], axis=2).min(1)
    assert d.min() > 6.7 and d.max() < 7.3


def rim(side=300.0, corner=3.0, r=5.0):
    """(triangles, outermost line) of a thick round rim along a square with small round corners."""
    c, o = [], []
    for k in range(4):
        w = np.linspace(-math.pi / 4, math.pi / 4, 13) + k * math.pi / 2
        m = side / 2 * np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]][k])
        w = w + math.pi / 4 - math.pi / 2
        d = np.stack([np.cos(w), np.sin(w), 0 * w], 1)
        c.append(np.array([*m, 0]) + corner * d)
        o.append(d)
    c, o = np.concatenate(c), np.concatenate(o)
    a = np.linspace(0, 2 * math.pi, 33)[:, None, None]
    g = c + r * (np.cos(a) * o + np.sin(a) * np.array([0, 0, 1.0]))
    g = np.concatenate([g, g[:, :1]], 1)
    p, q, s, t = g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]
    return np.concatenate([np.stack([p, s, q], 2).reshape(-1, 3, 3), np.stack([p, t, s], 2).reshape(-1, 3, 3)]), c + r * o


def test_the_curve_goes_through_measured_places_only_and_has_no_kinks():
    """[LIVE 2026-12-26] Points between two places lie on straight pieces: around a pillow's corner the round tool folded over itself there."""
    tris, line = rim()
    assert np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])).sum() > 0      # the faces look outwards, as Solid Edge's do
    on, _ = seams.laid(mesh_copy.closest(seams._spaced(line, True), tris)[0], True, tris, 8.0)
    q, off = seams.curve(on, True, tris, 4.0)
    assert np.linalg.norm(q[:, None] - on[None], axis=2).min(1).max() < 1e-3
    assert off <= seams.MISS * 4.0
    f = spine.Path(q, True)(np.linspace(0, 1, 4 * len(on), endpoint=False))[0]
    assert radii(on).min() > 6 and radii(f).min() > 0.6 * radii(on).min()


def test_a_line_in_two_halves_covers_everything():
    p = np.stack([np.arange(40.0), np.zeros(40), np.zeros(40)], 1)
    for closed in (True, False):
        a, b = (q for q, c in seams.halved(p, closed, 4.0) if not c)
        assert {tuple(x) for x in a} | {tuple(x) for x in b} == {tuple(x) for x in p}
        assert len({tuple(x) for x in a} & {tuple(x) for x in b}) >= 2


def test_where_the_seam_runs():
    asked = seams._asked
    for bad in (dict(path=None, plane=None, at=None), dict(path=[[0, 0, 0], [1, 0, 0]], plane="top", at=1)):
        with pytest.raises(ValueError, match="say where"):
            asked(**bad, near=None, f=1.0)
    for bad in (dict(plane="top", at=None), dict(plane=None, at=3)):
        with pytest.raises(ValueError, match="go together"):
            asked(path=None, **bad, near=None, f=1.0)
    for bad in ([[0, 0, 0]], [[0, 0], [1, 1]], [[0, 0, 0], [float("nan"), 0, 0]]):
        with pytest.raises(ValueError, match="2 or more points"):
            asked(bad, None, None, None, 1.0)
    (p, closed), _ = asked([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 0, 0]], None, None, None, 25.4)
    assert closed and len(p) == 3 and p[1].tolist() == [25.4, 0, 0]
    assert not asked([[0, 0, 0], [1, 0, 0], [1, 1, 0]], None, None, None, 1.0)[0][1]
    _, (plane, at, near) = asked(None, {"point": [1, 0, 0], "normal": [0, 0, 1]}, 2, [1, 1, 1], 25.4)
    assert plane == {"point": [25.4, 0, 0], "normal": [0, 0, 1]} and at == 50.8 and near.tolist() == [25.4] * 3


class Untouched:
    def __getattr__(self, name):
        raise AssertionError(f"Solid Edge was used: {name}")


@pytest.mark.parametrize("args, says", [
    (dict(width=0), "above 0"), (dict(cord=-1), "above 0"), (dict(rows=0), "rows: 1 to 5"), (dict(rows=9), "rows: 1 to 5"),
    (dict(cord=5, rows=2), "single line"), (dict(rows=2, apart=2), "apart must be more"), (dict(rows=2, width=6), "apart must be more")])
def test_refused_before_solid_edge_is_used(args, says):
    with pytest.raises(ValueError, match=says):
        seams.add_seam(Untouched(), "A", plane="top", at=5, **args)


@pytest.fixture
def cutter(monkeypatch):
    """Stand-ins for Solid Edge: `refuses(tool names)` says what it won't cut."""
    log = {"tools": {}, "cut": [], "dropped": []}
    monkeypatch.setattr(seams, "curve", lambda p, closed, tris, d: (p, 0.0))
    monkeypatch.setattr(seams, "_tube", lambda doc, name, p, closed, d: log["tools"].update({name: (len(p), closed)}))
    monkeypatch.setattr(seams, "_drop", lambda doc, names: log["dropped"].extend(names))

    def cut(doc, body, tools):
        ok = not log["refuses"](tools)
        log["cut"] += [tools] if ok else []
        return ok
    monkeypatch.setattr(seams, "_cut", cut)
    return log


LINES = [(np.zeros((40, 3)), True), (np.ones((40, 3)), True)]


def test_all_lines_in_one_cut(cutter):
    cutter["refuses"] = lambda tools: False
    assert seams._grooves(None, "A", LINES, 2.0, BALL) == []
    assert cutter["cut"] == [["SEAM TOOL 1", "SEAM TOOL 2"]] and cutter["dropped"] == ["SEAM TOOL 1", "SEAM TOOL 2"]


def test_a_refused_line_is_cut_in_halves_and_what_is_left_is_said(cutter):
    cutter["refuses"] = lambda tools: len(tools) > 1 or tools[0] in ("SEAM TOOL 2", "SEAM TOOL 4")
    lost = seams._grooves(None, "A", LINES, 2.0, BALL)
    assert cutter["cut"] == [["SEAM TOOL 1"], ["SEAM TOOL 3"]] and not cutter["tools"]["SEAM TOOL 3"][1]
    assert len(lost) == 1 and "the line near [1.0, 1.0, 1.0]" in lost[0]
    assert len(cutter["dropped"]) == 4                                   # no helper stays behind


def test_the_helpers_go_also_when_a_tool_fails(cutter, monkeypatch):
    def tube(doc, name, *rest):
        if name.endswith("2"):
            raise ValueError("the bar folds over itself")
    monkeypatch.setattr(seams, "_tube", tube)
    with pytest.raises(ValueError, match="folds"):
        seams._grooves(None, "A", LINES, 2.0, BALL)
    assert "SEAM TOOL 1" in cutter["dropped"]


def test_the_round_tool_is_a_plain_closed_bar(monkeypatch):
    seen = {}
    monkeypatch.setattr(bars, "_build", lambda doc, name, pl, over, more: seen.update(pl=pl, name=name) or 0)
    monkeypatch.setattr(seams.part, "_model_named", lambda doc, name: type("M", (), {"Body": None}))
    monkeypatch.setattr(seams.part, "body_volume", lambda body: 0.0)
    a = np.linspace(0, 2 * math.pi, 24, endpoint=False)
    seams._tube(None, "T", np.stack([100 * np.cos(a), 100 * np.sin(a), 0 * a], 1), True, 3.0)
    assert seen["name"] == "T"
