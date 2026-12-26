"""Reading whole parts (cutouts from any side, leaning pieces, tubes, curved boards) on real face lists of our own practice
parts (tests/unit/shapes, made for this purpose), no Solid Edge."""
import asyncio
import gzip
import json
import math
from pathlib import Path

import pytest

from solid_edge_mcp.se import shape_compare, shape_copy, shape_cuts, shape_pipe
from solid_edge_mcp.se import shape_features as F
from solid_edge_mcp.se import shape_geom as G
from solid_edge_mcp.tools import batch

HERE = Path(__file__).parent / "shapes"


def load(name):
    d = json.loads(gzip.decompress((HERE / f"{name}.json.gz").read_bytes()))
    return d["faces"], {int(k): v for k, v in d["edges"].items()}, d["volume"]


def read(name):
    faces, edges, volume = load(name)
    pieces = F.solids(faces, edges)
    assert len(pieces) == 1
    return F.read(pieces[0]["faces"], edges, volume, pieces[0]["hollows"])


def check_steps(r):
    steps, missing = F.steps_for(r, "B", (10.0, 20.0, 30.0))
    schemas = asyncio.run(batch._schemas())
    _, problems = batch._prepare(steps, "Part1", "mm", schemas)
    assert not problems and not missing
    return [s["tool"] for s in steps]


@pytest.mark.parametrize("name", ["bracket", "tilted_block", "apron", "bent_tube", "boat_top", "dished_cup", "pocket_pad",
                                  "open_ring"])
def test_every_face_is_explained_and_the_volume_agrees(name):
    r = read(name)
    assert r["complete"] and not r["obstacles"]
    assert abs(r["explained_pct"] - 100) < 0.01
    check_steps(r)


def test_cutouts_from_other_sides_are_features():
    r = read("bracket")
    assert [f["kind"] for f in r["features"]].count("cutout") == 6
    assert sum(not f["through"] for f in r["features"]) == 1


def test_a_leaning_piece_is_sketched_on_its_own_plane():
    r = read("tilted_block")
    assert r["bases"][0]["plane"] is None
    tools = check_steps(r)
    assert tools[0] == "add_plane" and tools.count("add_body") == 2


def test_slanted_holes_stay_holes():
    r = read("apron")
    assert not r["features"] and len(r["bases"][0]["holes"]) == 2
    assert all(len(h["parts"]) == 2 for h in r["bases"][0]["holes"])


def test_bent_tube_numbers():
    p = read("bent_tube")["bases"][0]
    assert [x["kind"] for x in p["pipe"]] == ["line", "bend", "line", "bend", "line"]
    assert (round(p["d"], 4), round(p["d_in"], 4)) == (22.3, 18.9)
    assert abs(p["length"] - 1165.897) < 0.001
    assert all(abs(x["radius"] - 58.6) < 1e-6 and abs(x["angle"] - math.pi / 2) < 1e-6 for x in p["pipe"] if x["kind"] == "bend")


@pytest.mark.parametrize("name", ["bent_tube", "open_ring"])
def test_partial_turns_start_on_their_plane_and_turn_towards_the_end(name):
    """revolve makes the turn from the sketch plane towards its normal: that must lead from the run's start to its end (in a
    ring with a hairline gap both ways round look almost the same)."""
    for run in (x for x in read(name)["bases"][0]["pipe"] if x["kind"] == "bend"):
        plane, turn = shape_pipe._run_steps(run, 12.4, [0.0] * 3, 0)
        a = math.radians(turn["angle_deg"])
        u, n = plane["x_dir"], plane["normal"]
        end = [c + run["radius"] * (math.cos(a) * i + math.sin(a) * j) for c, i, j in zip(plane["point"], u, n)]
        assert math.dist(end, run["b"]) < 1e-4


def test_turned_all_over_is_one_revolve():
    """A round cup with a dome (part of a big ball), a groove outside, a recess with broken edges inside."""
    faces, edges, _ = load("dished_cup")
    lo, hi = G.piece_box(faces, edges)
    assert hi[2] - lo[2] == pytest.approx(64.3) and hi[0] == pytest.approx(156.1, abs=1.0)          # not the whole ball
    r = read("dished_cup")
    assert [x["type"] for x in r["bases"][0]["layers"]] == ["turned"] and not r["features"] and not r["bases"][0]["holes"]
    assert check_steps(r) == ["add_body", "revolve"]


def test_a_cut_across_an_end_takes_all_of_the_stock_off():
    """A leaning tube coped onto a post that leans the other way: the stock is longer than the tube, nothing may stay."""
    r = read("coped_tube")
    b, = r["bases"]
    cope, = b["cuts"]
    fr, lp = (cope["a"], cope["b"], cope["d"]), G.outline_points(cope["lp"]["pts"])
    end = b["stock"]["from"] - shape_cuts.PAST if abs(b["stock"]["from"] - 0.0) < 40 else b["stock"]["to"] + shape_cuts.PAST
    xs, ys = ([p[k] for lo in b["stock"]["loops"] for p in lo["pts"]] for k in (0, 1))
    for x in (min(xs) + 0.1, max(xs) - 0.1):
        for y in (min(ys) + 0.1, max(ys) - 0.1):
            assert G.inside([G.dot([x, y, end], d) for d in fr], lp)
    assert not r["obstacles"] and check_steps(r).count("extrude") == 3


def test_a_leg_lofted_sideways_is_a_block_cut_by_one_closed_surface():
    r = read("oblique_leg")
    assert not r["obstacles"] and check_steps(r).count("spline_surface") == 1


def test_a_pad_on_a_pocket_floor_goes_back_after_the_pocket():
    r = read("pocket_pad")
    assert [f["mode"] for f in r["features"]] == ["cut", "add"]


def test_under_bevel_is_one_chamfer():
    r = read("boat_top")
    lay = r["bases"][0]["layers"]
    assert len(lay) == 1 and lay[0]["bevels"][0]["segments"] == "all"
    assert (round(lay[0]["bevels"][0]["setback"], 3), round(lay[0]["bevels"][0]["height"], 3)) == (46.3, 20.9)
    st = F.steps_for(r, "B")[0]
    assert st[-1]["tool"] == "add_chamfer" and st[-1]["on_face"] == "bottom" and st[-1]["setback2"] == 20.9


def test_board_curved_on_both_faces():
    r = read("shell_seat")
    b = r["bases"][0]
    assert r["complete"] and [c["op"] for c in b["cuts"]] == ["skin", "skin"]
    assert G.describe(b["stock"]["loops"][0]["pts"])["size"] == pytest.approx([452.6, 428.3], abs=1e-3)
    tools = check_steps(r)
    assert tools.count("spline_surface") == tools.count("cut_with_surface") == 2


def test_offset_law_matches_the_real_offset():
    pts = [[0, 0, 0], [100, 0, 0.3], [100, 60, 0], [0, 60, 0]]
    per, c = G._offset_law(pts)
    square = [[0, 0, 0], [100, 0, 0], [100, 60, 0], [0, 60, 0]]
    p2, c2 = G._offset_law(square)
    assert p2 == 320 and c2 == pytest.approx(4)
    assert 6000 - p2 * 5 + c2 * 25 == pytest.approx(90 * 50)
    assert per > p2


def test_an_outline_is_never_closed_through_solid_material():
    """A shoulder with a tenon standing on it is no through cut."""
    faces, edges, _ = load("apron")
    r = shape_cuts.read(faces, edges, G.FRAMES["front"])
    assert r is None or r["open"]


# ---- rounds (recreate_shape) -------------------------------------------------------
def test_cushion_rounds_are_found_and_told_apart():
    faces, edges, volume = load("cushion")
    r = F.read(faces, edges, volume)
    assert not r["complete"] and r["obstacles"]
    rounds = shape_copy.find_rounds(faces, edges)
    radii = {round(shape_copy.round_radius(f), 2) for f in rounds}
    assert {22.0, 14.0} <= radii
    first = shape_copy.round_sets(faces, edges, r)[0]
    assert all(not (f["kind"] == "cylinder" and G.parallel(f["axis"], (0, 0, 1))) for f in first)     # plan corners stay


def test_a_bowed_side_is_no_edge_round():
    faces, edges, _ = load("cushion")
    f = next(f for f in shape_copy.find_rounds(faces, edges) if f["kind"] == "cylinder")
    size = math.dist(*G.piece_box(faces, edges))
    bowed = [dict(x, r=0.6 * size) if x is f else x for x in faces]
    assert f["id"] not in {x["id"] for x in shape_copy.find_rounds(bowed, edges)}


def test_edges_get_the_radius_of_the_round_that_sat_on_them():
    def edge(i, a, b):
        return {"id": i, "kind": "line", "pts": [a, b], "closed": False, "faces": []}
    sharp = {1: edge(1, [0, 0, 10], [100, 0, 10]), 2: edge(2, [0, 0, 0], [100, 0, 0]), 3: edge(3, [0, 50, 0], [100, 50, 0])}
    before = {9: edge(9, [0, 50, 0], [100, 50, 0])}
    top = {"kind": "cylinder", "r": 4.0, "samples": [([x, 1.2, 8.8], [0, -1, 1]) for x in (0, 50, 100)]}
    low = {"kind": "cylinder", "r": 2.0, "samples": [([x, 0.6, 0.6], [0, -1, -1]) for x in (0, 50, 100)]}
    got = shape_copy.rounded_edges(sharp, before, [top, low])
    assert got == [{"radius": 4.0, "near": [[50.0, 0.0, 10.0]]}, {"radius": 2.0, "near": [[50.0, 0.0, 0.0]]}]


def test_a_part_equals_itself_and_no_other():
    a = load("boat_top")
    side = {"faces": a[0], "edges": a[1], "box": G.piece_box(a[0], a[1])}
    assert shape_compare.compare(side, side)["bad"] == 0
    moved = json.loads(json.dumps(a[0]))
    flat = next(f for f in moved if f["kind"] == "plane" and f["n"][2] > 0.9)
    flat["pt"][2] -= 0.5
    r = shape_compare.compare(side, {**side, "faces": moved})
    assert r is None or r["bad"] > 0
