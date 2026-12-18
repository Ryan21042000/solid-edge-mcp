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


# ---- Task 2: boxes, rods, body operations ----------------------------------------------------------------------
def test_panels_inch_and_panel_mm_mix():
    s = sim({"tool": "add_panels", "units": "in",
             "panels": [{"name": "SIDE", "x": 0, "y": 0, "z": 0, "width": 1, "depth": 20, "height": 30}]},
            {"tool": "add_body", "name": "SHELF"},
            {"tool": "add_panel", "x_mm": 25.4, "y_mm": 0, "z_mm": 254, "width_mm": 508, "depth_mm": 508,
             "height_mm": 19.05})
    assert box(s, "SIDE", "in") == [0, 0, 0, 1, 20, 30]
    assert box(s, "SHELF", "in") == [1, 0, 10, 21, 20, 10.75]


LEFT = {"tool": "add_panels", "units": "in",
        "panels": [{"name": "LEFT", "x": -26.5, "y": 0, "z": 0, "width": 4.25, "depth": 20, "height": 30}]}


def test_mirror_right_at_zero_flips_x():
    s = sim(LEFT, {"tool": "mirror_body", "body": "LEFT", "new_name": "RIGHT", "plane": "right"})
    assert box(s, "RIGHT", "in") == [22.25, 0, 0, 26.5, 20, 30]
    assert box(s, "LEFT", "in") == [-26.5, 0, 0, -22.25, 20, 30]


def test_mirror_front_at_offset():
    s = sim(LEFT, {"tool": "mirror_body", "body": "LEFT", "new_name": "BACK", "plane": "front", "at": 25,
                   "units": "in"})
    assert box(s, "BACK", "in") == [-26.5, 30, 0, -22.25, 50, 30]


def test_pattern_body_copies_named():
    s = sim({"tool": "add_panels", "panels": [{"name": "B1", "x": 0, "y": 0, "z": 0, "width": 2, "depth": 2,
                                               "height": 2}]},
            {"tool": "pattern_body", "body": "B1", "axis": "x", "count": 3, "spacing": 10, "names": ["B2", "B3"]})
    assert box(s, "B2") == [10, 0, 0, 12, 2, 2]
    assert box(s, "B3") == [20, 0, 0, 22, 2, 2]
    s = sim({"tool": "add_panels", "panels": [{"name": "R", "x": 0, "y": 0, "z": 0, "width": 2, "depth": 2,
                                               "height": 2}]},
            {"tool": "pattern_body", "body": "R", "axis": "z", "count": 2, "spacing": 5})
    assert box(s, "R 2") == [0, 0, 5, 2, 2, 7]


def test_edit_body_move_and_new_max():
    s = sim({"tool": "add_panels", "panels": [{"name": "P", "x": 0, "y": 0, "z": 0, "width": 10, "depth": 10,
                                               "height": 10}]},
            {"tool": "edit_body", "body": "P", "move": [0, 0, 2]},
            {"tool": "edit_body", "body": "P", "new_max": [None, None, 40]},
            {"tool": "edit_body", "body": "P", "new_min": [-5, None, None]})
    assert box(s, "P") == [-5, 0, 2, 10, 10, 40]


def test_move_faces_whole_body_move_and_rotate_copy():
    s = sim({"tool": "add_panels", "panels": [{"name": "A", "x": 0, "y": 0, "z": 0, "width": 10, "depth": 2,
                                               "height": 1}]},
            {"tool": "move_faces", "body": "A", "whole_body": True, "direction": [0, 0, -1], "distance": 3},
            {"tool": "move_faces", "body": "A", "whole_body": True, "angle": 90, "axis_start": [0, 0, 0],
             "axis_end": [0, 0, 1], "copy_name": "A2"},
            {"tool": "move_faces", "body": "A", "whole_body": True, "angle": 90, "axis": "z", "copy_name": "A3"})
    assert box(s, "A") == pytest.approx([0, 0, -3, 10, 2, -2], abs=1e-6)
    assert box(s, "A2") == pytest.approx([-2, 0, -3, 0, 10, -2], abs=1e-6)
    assert box(s, "A3") == pytest.approx([4, -4, -3, 6, 6, -2], abs=1e-6)   # about the body centre (5, 1)


def test_move_faces_one_side_not_drawn():
    s = sim({"tool": "add_panels", "panels": [{"name": "A", "x": 0, "y": 0, "z": 0, "width": 1, "depth": 1,
                                               "height": 1}]},
            {"tool": "move_faces", "body": "A", "side": "top", "direction": [0, 0, 1], "distance": 3})
    assert [d["n"] for d in s.not_drawn] == [2]
    assert box(s, "A") == [0, 0, 0, 1, 1, 1]


def test_rod_box():
    s = sim({"tool": "add_rod", "name": "ROD", "start": [0, 0, 0], "end": [0, 0, 10], "diameter": 2,
             "mirror_name": "ROD2", "mirror_plane": "right"})
    assert box(s, "ROD") == pytest.approx([-1, -1, 0, 1, 1, 10], abs=1e-6)
    assert "ROD2" in s.bodies


def test_delete_rename_union():
    panels = [{"name": n, "x": i * 10, "y": 0, "z": 0, "width": 5, "depth": 5, "height": 5}
              for i, n in enumerate(["A", "B", "C", "D"])]
    s = sim({"tool": "add_panels", "panels": panels},
            {"tool": "delete_body", "body": "D"},                          # dry run: nothing goes
            {"tool": "delete_body", "body": "C", "dry_run": False},
            {"tool": "rename_body", "old_name": "B", "new_name": "BB"},
            {"tool": "union", "bodies": ["A", "BB"], "new_name": "AB"})
    assert sorted(s.bodies) == ["AB", "D"]
    assert box(s, "AB") == [0, 0, 0, 15, 5, 5]


def test_step_on_missing_body_goes_to_not_drawn():
    s = sim({"tool": "add_body", "name": "X"},
            {"tool": "mirror_body", "body": "NOPE", "new_name": "Y"})
    assert s.not_drawn[-1]["reason"] == "body 'NOPE' not drawn"


def test_add_round_and_holes_listed():
    s = sim(*TOP,
            {"tool": "add_round", "body": "TOP", "radius": 0.25, "parallel_to": "z"},
            {"tool": "check_design"},
            {"tool": "set_color", "body": "TOP", "rgb": [200, 0, 0]})
    tools = [d["tool"] for d in s.not_drawn]
    assert tools == ["add_round"]
    assert s.drawn == 5


def test_delete_of_a_body_not_in_the_list_is_quiet():
    """A rebuild list often starts by deleting the old bodies, which only exist in Solid Edge."""
    s = sim(*TOP, {"tool": "delete_body", "body": "OLD TOP", "dry_run": False})
    assert s.not_drawn == [] and s.drawn == 4


def test_wrong_argument_types_are_listed_not_crashing():
    s = sim({"tool": "add_body", "name": "W"},
            {"tool": "sketch_shape", "plane": "top", "kind": 5, "center": [0, 0], "width": 1, "height": 1},
            {"tool": "sketch_from_points", "plane": "top", "points": 7},
            {"tool": "add_panels", "panels": [{"name": "P"}]})
    assert [d["n"] for d in s.not_drawn] == [2, 3, 4]
    assert all(d["reason"].startswith("bad arguments") for d in s.not_drawn)


# ---- frames: what each step changed (for the animated popup) ---------------------------------------------------
def test_frames_record_each_step_change():
    s = sim(*TOP,
            {"tool": "mirror_body", "body": "TOP", "new_name": "TOP 2", "plane": "top", "at": 40},
            {"tool": "sketch_circle", "plane": "top", "cx": 0, "cy": 0, "diameter": 2},
            {"tool": "extrude", "profile_id": "$5.profile_id", "mode": "cut", "through_all": True,
             "cut_bodies": ["TOP"]},
            {"tool": "rename_body", "old_name": "TOP 2", "new_name": "LID"},
            {"tool": "add_round", "body": "LID", "radius": 0.1}, units="in")
    f = s.frames
    assert [x["n"] for x in f] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert list(f[2]["set"]) == ["TOP"] and f[2]["gone"] == []              # the extrude makes TOP
    assert list(f[3]["set"]) == ["TOP 2"]
    assert f[4]["set"] == {}                                                 # a sketch changes no body
    assert list(f[5]["set"]) == ["TOP"] and len(f[5]["set"]["TOP"]["cuts"]) == 1
    assert list(f[6]["set"]) == ["LID"] and f[6]["gone"] == ["TOP 2"]
    assert f[7]["drawn"] is False
    solid = f[2]["set"]["TOP"]["solids"][0]
    assert len(solid["loop"]) == 4 and solid["vec"] == [0, 0, 25.4]
