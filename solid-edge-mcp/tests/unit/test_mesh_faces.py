"""Exact faces and native steps from triangle meshes (no Solid Edge): every mesh is made here by formula, so its true faces are
known. Coarse (12 facets a turn) and fine, straight and turned into an odd direction with float32 numbers."""
import asyncio
import math

import numpy as np
import pytest

from solid_edge_mcp.se import mesh_faces as M
from solid_edge_mcp.tools import batch


# ---- meshes by formula ------------------------------------------------------------
def fan(p):
    """A flat convex outline as triangles."""
    return [np.array([p[0], p[i], p[i + 1]]) for i in range(1, len(p) - 1)]


def ribbon(a, b, loop=False):
    """The skin between two lines of points."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if loop:
        a, b = np.vstack([a, a[:1]]), np.vstack([b, b[:1]])
    return [t for i in range(len(a) - 1) for t in (np.array([a[i], a[i + 1], b[i + 1]]), np.array([a[i], b[i + 1], b[i]]))]


def solid(tris):
    """Without the triangles that have no area, looking outward."""
    t = np.array(tris, float)
    t = t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-9]
    return t if np.einsum("ij,ij->", t[:, 0], np.cross(t[:, 1], t[:, 2])) > 0 else t[:, ::-1]


def circle(n, r=1.0, start=0.0):
    a = start + 2 * math.pi * np.arange(n) / n
    return np.stack([r * np.cos(a), r * np.sin(a)], 1)


def turned(profile, n):
    """A closed half section [(r, z)] turned about the z axis in n steps."""
    rings = [np.c_[circle(n, r), np.full(n, z)] for r, z in profile]
    return solid([t for p, q in zip(rings, rings[1:] + rings[:1]) for t in ribbon(p, q, True)])


def box(x, y, z):
    p = np.array([[0, 0, 0], [x, 0, 0], [x, y, 0], [0, y, 0]], float)
    q = p + [0, 0, z]
    return solid(ribbon(p, q, True) + fan(p[::-1]) + fan(q))


def drilled(w, h, r, n):
    """A square block with a hole through its middle."""
    ring = circle(n, r, math.pi / 4)
    out = []
    corner = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]]) * w / 2
    for z, way in ((0.0, -1), (h, 1)):
        for s in range(4):
            c0, c1, p = corner[s], corner[(s + 1) % 4], [ring[(s * n // 4 + i) % n] for i in range(n // 4 + 1)]
            m = n // 8
            cells = [(c0, p[i + 1], p[i]) for i in range(m)] + [(c0, c1, p[m])] + [(c1, p[i + 1], p[i]) for i in range(m, n // 4)]
            out += [np.array([[*q, z] for q in t])[::way] for t in cells]
    low, base = np.c_[ring, np.zeros(n)], np.c_[corner, np.zeros(4)]
    return solid(out + [t[::-1] for t in ribbon(low, low + [0, 0, h], True)] + ribbon(base, base + [0, 0, h], True))


def cut_bar(r0, r1, length, n, low, high):
    """A tapered round bar along z between two leaning planes (point, normal)."""
    foot, head = np.c_[circle(n, r0), np.zeros(n)], np.c_[circle(n, r1), np.full(n, length)]

    def at(p, m):
        return foot + (((np.array(p) - foot) @ m) / ((head - foot) @ m))[:, None] * (head - foot)
    lo, hi = at(*low), at(*high)
    return solid(ribbon(lo, hi, True) + fan(lo[::-1]) + fan(hi))


def coped(length, w, h, r0, r1, n):
    """A board along x whose ends are hollowed to fit upright round bars (n facets a turn; radius r0 at its underside, r1 on
    top) that stand at x = 0 and x = length."""
    step = 2 * math.pi / n
    ends = []
    for r, z in ((r0, -h / 2), (r1, h / 2)):
        rim = np.array([(r * math.sin(i * step), r * math.cos(i * step)) for i in range(-n // 4, n // 4 + 1)])
        ends.append((rim, z))
    k = int(math.asin(w / 2 / max(r0, r1)) / step)
    a = [i * step for i in range(-k, k + 1)]
    lines = []
    for (rim, z), r in zip(ends, (r0, r1)):
        ys = [-w / 2] + [r * math.sin(b) for b in a] + [w / 2]
        xs = np.interp(ys, rim[:, 0], rim[:, 1])             # on the facets, as a mesh that was cut has it
        lines.append((np.c_[xs, ys, np.full(len(ys), z)], np.c_[length - xs, ys, np.full(len(ys), z)]))
    (la, lb), (ha, hb) = lines
    out = ribbon(la, lb) + [t[::-1] for t in ribbon(ha, hb)] + [t[::-1] for t in ribbon(la, ha)] + ribbon(lb, hb)
    for i, way in ((0, -1), (-1, 1)):
        out += [t[::way] for t in fan(np.array([la[i], lb[i], hb[i], ha[i]]))]
    return solid(out)


def soft_box(x, y, z, r, n):
    """A box with all edges rounded, n steps to a quarter turn (n = 1: chamfers)."""
    half = np.array([x, y, z]) / 2 - r
    lat = [(-math.pi / 2 + math.pi / 2 * i / n, -1) for i in range(n + 1)] + [(math.pi / 2 * i / n, 1) for i in range(n + 1)]
    lon = [(math.pi / 2 * (q + i / n), q) for q in range(4) for i in range(n + 1)]
    sx, sy = (1, -1, -1, 1), (1, 1, -1, -1)
    grid = [[np.array([sx[q] * half[0] + r * math.cos(a) * math.cos(b), sy[q] * half[1] + r * math.cos(a) * math.sin(b),
                       s * half[2] + r * math.sin(a)]) for b, q in lon] for a, s in lat]
    out = [t for p, q in zip(grid, grid[1:]) for t in ribbon(p, q, True)]
    return solid(out + fan([grid[-1][i * (n + 1)] for i in range(4)]) + fan([grid[0][i * (n + 1)] for i in range(4)][::-1]))


def ball_end(r, length, n, m):
    """A round bar with half a ball on top."""
    arc = [(r * math.cos(a), length + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, m + 1)[1:-1]]
    return turned([(0.0, 0.0), (r, 0.0), (r, length), *arc, (0.0, length + r)], n)


def odd(tris):
    """Turned into a direction that fits no axis, far from the origin, in float32."""
    w = np.array([1.0, 2.0, 3.0]) / math.sqrt(14)
    k = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    turn = np.eye(3) + math.sin(0.65) * k + (1 - math.cos(0.65)) * k @ k
    return (tris @ turn.T + [100.0, -40.0, 250.0]).astype(np.float32).astype(float)


SHAFT = [(0, 0), (20, 0), (20, 50), (12, 50), (12, 90), (15, 90), (15, 130), (0, 130)]
RIM = [(7 + 2.5 * math.sin(a), 2.5 - 2.5 * math.cos(a)) for a in np.linspace(0, math.pi / 2, 5)[1:]]
FOOT = [(0, 0), (7, 0), *RIM, (9.5, 6), (0, 6)]
LOW, HIGH = ((0, 0, 20), (0.1, 0.05, 1)), ((0, 0, 560), (-0.3, 0.1, 1))
PIE = math.pi


def cone_volume(r0, r1, h):
    return PIE * h * (r0 * r0 + r0 * r1 + r1 * r1) / 3


# name: (mesh, faces found, true volume or None)
SHAPES = {
    "box": (lambda: box(400, 60, 20), {"plane": 6}, 480000.0),
    "hole": (lambda: drilled(60, 20, 8, 24), {"cylinder": 1, "plane": 6}, 72000 - PIE * 64 * 20),
    "coarse shaft": (lambda: turned(SHAFT, 12), {"cylinder": 3, "plane": 4}, PIE * (400 * 50 + 144 * 40 + 225 * 40)),
    "fine shaft": (lambda: turned(SHAFT, 48), {"cylinder": 3, "plane": 4}, PIE * (400 * 50 + 144 * 40 + 225 * 40)),
    "coarse leg": (lambda: cut_bar(12, 18, 600, 12, LOW, HIGH), {"cone": 1, "plane": 2}, None),
    "leg": (lambda: cut_bar(12, 18, 600, 36, LOW, HIGH), {"cone": 1, "plane": 2}, None),
    "coped board": (lambda: coped(300, 25, 50, 18, 18, 36), {"cylinder": 2, "plane": 4}, None),
    "board between tapered legs": (lambda: coped(300, 25, 50, 17, 18, 36), {"cone": 2, "plane": 4}, None),
    "tube": (lambda: turned([(20, 0), (25, 0), (25, 300), (20, 300)], 12), {"cylinder": 2, "plane": 2}, PIE * 225 * 300),
    "ball end": (lambda: ball_end(10, 60, 32, 8), {"cylinder": 1, "plane": 1, "sphere": 1}, PIE * (6000 + 2000 / 3)),
    "coarse ball end": (lambda: ball_end(10, 60, 12, 3), {"cylinder": 1, "plane": 1, "sphere": 1}, PIE * (6000 + 2000 / 3)),
    "chamfered box": (lambda: soft_box(120, 80, 30, 5, 1), {"plane": 26}, None),
    "ring": (lambda: turned([(30 + p, q) for p, q in circle(16, 6)], 48), {"torus": 1}, 2 * PIE ** 2 * 30 * 36),
}


def check_steps(plan):
    _, problems = batch._prepare(plan["steps"], "Part1", "mm", asyncio.run(batch._schemas()))
    assert plan["steps"] and not problems
    assert plan["missing"] == []
    return [s["tool"] for s in plan["steps"]]


# ---- tests --------------------------------------------------------------------------
@pytest.mark.parametrize("turn", [lambda t: t, odd], ids=["straight", "odd"])
@pytest.mark.parametrize("name", SHAPES)
def test_the_faces_a_mesh_was_made_from_come_back_with_steps(name, turn):
    make, faces, volume = SHAPES[name]
    plan = M.plan_mesh(turn(make()), "Piece")
    m = plan["mesh"]
    assert m["found"] == faces and not m["free"] and not m["rounds"]
    assert m["off"] < 1e-4
    if volume:                                               # the facets' share is put back, coarse as they are
        assert m["smooth_volume"] == pytest.approx(volume, rel=2e-3)
    check_steps(plan)


def test_every_edge_joins_two_faces_and_lies_on_both():
    m = M.read_mesh(odd(cut_bar(12, 18, 600, 24, LOW, HIGH)))
    by_id = {f["id"]: f for f in m["faces"]}
    assert len(m["edges"]) == 2
    for e in m["edges"].values():
        assert len(e["faces"]) == 2 and e["closed"]
        for f in (by_id[i] for i in e["faces"]):
            s = {"kind": "plane", "base": np.array(f["pt"]), "axis": np.array(f["n"])} if f["kind"] == "plane" else M._as_surface(f)
            assert np.abs(M.gap(s, np.array(e["pts"]))).max() < 1e-6


def test_a_taper_has_its_true_angle_although_no_corner_of_the_mesh_shows_it():
    cone = next(f for f in M.read_mesh(odd(cut_bar(12, 18, 600, 12, LOW, HIGH)))["faces"] if f["kind"] == "cone")
    assert cone["r2"] == pytest.approx(math.degrees(math.atan(6 / 600)), abs=1e-4)


def test_a_leg_is_one_turned_bar_with_two_cuts():
    tools = check_steps(M.plan_mesh(cut_bar(12, 18, 600, 36, LOW, HIGH), "Leg"))
    assert tools == ["add_body", "revolve"] + 2 * ["add_plane", "sketch_from_points", "extrude"]


def test_a_board_between_tapered_legs_is_a_straight_board_with_two_turned_cuts():
    plan = M.plan_mesh(coped(300, 25, 50, 17, 18, 36), "Rail")
    check_steps(plan)
    assert [c["op"] for c in plan["reading"][0]["cuts"]] == ["round", "round"]


@pytest.mark.parametrize("turn", [lambda t: t, odd], ids=["straight", "odd"])
@pytest.mark.parametrize("steps", [3, 8])
def test_edge_rounds_come_off_and_go_back_on_as_rounds(steps, turn):
    plan = M.plan_mesh(turn(soft_box(120, 80, 30, 5, steps)), "Block")
    m = plan["mesh"]
    assert [f["kind"] for f in m["faces"]] == ["plane"] * 6 and len(m["edges"]) == 12
    assert len(plan["rounds"]) == 12 and {r["r"] for r in plan["rounds"]} == {5.0}
    tools = check_steps(plan)
    assert tools[-1] == "add_round" and len(plan["steps"][-1]["near"]) == 12
    assert plan["reading"][0]["volume"] == pytest.approx(120 * 80 * 30, rel=1e-6)


def test_a_rounds_point_lies_on_the_sharp_edge():
    plan = M.plan_mesh(soft_box(120, 80, 30, 5, 8), "Block")
    for p in plan["steps"][-1]["near"]:
        assert sum(abs(abs(v) - h) < 1e-4 for v, h in zip(p, (60, 40, 15))) == 2


def test_a_turned_foot_with_a_round_rim():
    plan = M.plan_mesh(odd(turned(FOOT, 32)), "Foot")
    assert [r["r"] for r in plan["rounds"]] == [2.5]
    assert check_steps(plan)[-1] == "add_round"


def test_triangles_in_any_order_and_direction_give_the_same_solid():
    t = drilled(60, 20, 8, 24)
    k = np.random.default_rng(3)
    mixed = t[k.permutation(len(t))]
    flip = k.random(len(t)) < 0.5
    mixed[flip] = mixed[flip][:, ::-1]
    assert M.read_mesh(mixed)["smooth_volume"] == pytest.approx(M.read_mesh(t)["smooth_volume"], rel=1e-9)


def test_a_closed_hollow_is_taken_away():
    inner = box(40, 30, 10) + [20, 20, 5]
    plan = M.plan_mesh(np.concatenate([box(80, 70, 20), inner]), "Case")
    assert plan["mesh"]["volume"] == pytest.approx(80 * 70 * 20 - 40 * 30 * 10)
    assert "subtract" in check_steps(plan)


def test_two_loose_pieces_become_two_bodies():
    plan = M.plan_mesh(np.concatenate([box(80, 70, 20), box(10, 10, 10) + [200, 0, 0]]), "Set")
    assert [s["name"] for s in plan["steps"] if s["tool"] == "add_body"] == ["Set", "Set PIECE 2"]


def wavy(n, high):
    """A block whose top is a soft wave."""
    x, y = np.meshgrid(np.linspace(0, 200, n), np.linspace(0, 100, n))
    top = np.stack([x, y, 20 + high * np.sin(x / 40) * np.cos(y / 35)], 2)
    low = top * [1, 1, 0]
    out = [t for a, b in zip(top, top[1:]) for t in ribbon(b, a)] + [t for a, b in zip(low, low[1:]) for t in ribbon(a, b)]
    for a, b in ((low[0], top[0]), (top[-1], low[-1]), (top[:, 0], low[:, 0]), (low[:, -1], top[:, -1])):
        out += ribbon(a, b)
    return solid([t[::-1] for t in out])


def test_a_free_form_face_is_said_to_be_one():
    m = M.read_mesh(odd(wavy(25, 6.0)))
    assert len(m["free"]) == 1
    face = next(f for f in m["faces"] if f["id"] == m["free"][0])
    assert face["kind"] == "other" and face["nurbs"]
    assert m["off"] < 0.1


def test_a_nearly_flat_face_is_taken_as_flat_and_the_notes_say_so():
    m = M.read_mesh(wavy(15, 0.04))
    assert not m["free"] and any("taken as flat" in n for n in m["notes"])
    assert 0.02 < m["off"] < 0.05
    assert M.read_mesh(wavy(15, 0.04), tol=0.01)["free"]


def test_no_solid_no_answer():
    with pytest.raises(ValueError, match="at least 4 triangles"):
        M.read_mesh(np.zeros((2, 3, 3)))
    with pytest.raises(ValueError, match="no triangle with an area"):
        M.read_mesh(np.zeros((8, 3, 3)))


def test_an_open_mesh_is_read_but_said_to_be_open():
    assert any("not closed" in n for n in M.read_mesh(box(80, 70, 20)[:-1])["notes"])
