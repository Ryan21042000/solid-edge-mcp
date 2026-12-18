"""Build sketch simulation (build_steps preview): steps -> bodies of prisms, no Solid Edge."""
import asyncio

import pytest

from solid_edge_mcp import server  # noqa: F401  (server registers every tool)
from solid_edge_mcp.tools import batch


def calls(*steps, units=None):
    """The real build_steps validation, so the simulation sees exactly what a build would run."""
    schemas = asyncio.run(batch._schemas())
    out, problems = batch._prepare(list(steps), "P.par", units, schemas)
    assert problems == []
    return out


def sim(*steps, units=None):
    from solid_edge_mcp.preview.simulate import simulate
    return simulate(calls(*steps, units=units))


def box(s, name, units="mm"):
    from solid_edge_mcp.preview.simulate import from_mm
    return [round(from_mm(v, units), 4) for v in s.bodies[name].box()]


TOP = [{"tool": "add_body", "name": "TOP"},
       {"tool": "sketch_rectangle", "plane": "top", "offset": 30, "x": -12, "y": -10, "width": 24, "height": 20},
       {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 1}]


def test_rectangle_extrude_add_top_inches():
    s = sim(*TOP, units="in")
    assert box(s, "TOP", "in") == [-12, -10, 30, 12, 10, 31]
    assert s.drawn == 3 and s.not_drawn == []


def test_front_plane_maps_to_minus_y_and_reverse_direction():
    s = sim({"tool": "add_body", "name": "DOOR"},
            {"tool": "sketch_rectangle", "plane": "front", "offset": 2, "x": 0, "y": 0, "width": 10, "height": 20},
            {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 1, "direction": "reverse"})
    # front plane: sketch x -> X, sketch y -> Z, normal -Y; offset 2 along the normal = y -2; reverse = +Y
    assert box(s, "DOOR") == [0, -2, 0, 10, -1, 20]


def test_right_plane_and_symmetric_extrude_centres_on_plane():
    s = sim({"tool": "add_body", "name": "FIN"},
            {"tool": "sketch_rectangle", "plane": "right", "offset": 5, "x": 0, "y": 0, "width": 8, "height": 4},
            {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 2, "direction": "symmetric"})
    assert box(s, "FIN") == [4, 0, 0, 6, 8, 4]


def test_cut_is_kept_as_cut_not_subtracted():
    s = sim(*TOP,
            {"tool": "sketch_circle", "plane": "top", "cx": 0, "cy": 0, "diameter": 2},
            {"tool": "extrude", "profile_id": "$4.profile_id", "mode": "cut", "through_all": True,
             "cut_bodies": ["TOP"]}, units="in")
    assert box(s, "TOP", "in") == [-12, -10, 30, 12, 10, 31]
    assert [name for name, _ in s.cuts] == ["TOP"]
    cut = s.cuts[0][1]
    zs = [p[2] for p in cut.loop] + [p[2] + cut.vec[2] for p in cut.loop]
    assert min(zs) <= 30 * 25.4 + 1e-6 and max(zs) >= 31 * 25.4 - 1e-6   # through the whole top


def test_circle_shape_and_points_outlines():
    s = sim({"tool": "add_body", "name": "PIN"},
            {"tool": "sketch_circle", "plane": "top", "cx": 1, "cy": 1, "diameter": 2},
            {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 3},
            {"tool": "add_body", "name": "OVAL"},
            {"tool": "sketch_shape", "plane": "top", "kind": "ellipse", "center": [0, 0], "width": 4, "height": 2},
            {"tool": "extrude", "profile_id": "$5.profile_id", "distance": 1},
            {"tool": "add_body", "name": "BLOB"},
            {"tool": "sketch_from_points", "plane": "top", "smooth": True,
             "points": [[0, 0], [5, 0], [5, 3], [0, 3]]},
            {"tool": "extrude", "profile_id": "$8.profile_id", "distance": 1})
    assert box(s, "PIN") == pytest.approx([0, 0, 0, 2, 2, 3], abs=1e-6)
    assert box(s, "OVAL") == pytest.approx([-2, -1, 0, 2, 1, 1], abs=1e-6)
    assert box(s, "BLOB") == [0, 0, 0, 5, 3, 1]


def test_sketch_profile_corners_with_radius_box():
    s = sim({"tool": "add_body", "name": "PLATE"},
            {"tool": "sketch_profile", "plane": "top",
             "corners": [[-5, -5, 1], [5, -5, 1], [5, 5, 1], [-5, 5, 1]]},
            {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 1})
    assert box(s, "PLATE") == pytest.approx([-5, -5, 0, 5, 5, 1], abs=1e-6)
    assert len(s.bodies["PLATE"].solids[0].loop) > 4   # the radii are drawn as arcs


def test_sketch_on_add_plane_id_not_drawn():
    s = sim({"tool": "add_plane", "base": "top", "tilt_deg": 10, "tilt_axis": "x"},
            {"tool": "add_body", "name": "TILT"},
            {"tool": "sketch_rectangle", "plane": "$1.plane_id", "x": 0, "y": 0, "width": 5, "height": 5},
            {"tool": "extrude", "profile_id": "$3.profile_id", "distance": 1})
    tools = [(d["n"], d["tool"]) for d in s.not_drawn]
    assert (3, "sketch_rectangle") in tools and (4, "extrude") in tools
    assert "TILT" not in s.bodies or s.bodies["TILT"].box() is None
