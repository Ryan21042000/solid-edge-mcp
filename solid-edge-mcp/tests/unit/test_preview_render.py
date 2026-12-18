"""Build sketch picture: a Sim drawn to a PNG + the summary of sizes (no Solid Edge)."""
import os
import time

from PIL import Image

from solid_edge_mcp.preview.simulate import Sim, simulate
from test_preview_simulate import TOP, calls


NIGHTSTAND = [*TOP,
              {"tool": "add_panels", "panels": [{"name": "BASE", "x": -12, "y": -10, "z": 0, "width": 24,
                                                 "depth": 20, "height": 30}]},
              {"tool": "sketch_circle", "plane": "front", "cx": 0, "cy": 15, "diameter": 2},
              {"tool": "extrude", "profile_id": "$5.profile_id", "mode": "cut", "distance": 1,
               "cut_bodies": ["BASE"], "direction": "reverse"},
              {"tool": "add_round", "body": "TOP", "radius": 0.25}]


def nightstand():
    return simulate(calls(*NIGHTSTAND, units="in"))


def test_render_writes_png_of_size(tmp_path):
    from solid_edge_mcp.preview.render import render
    path, summary = render(nightstand(), "in", tmp_path, title="Nightstand")
    assert path.exists() and path.parent == tmp_path and path.suffix == ".png"
    assert Image.open(path).size == (1500, 900)
    assert summary["picture"] == str(path)


def test_summary_overall_in_inches(tmp_path):
    from solid_edge_mcp.preview.render import render
    _, summary = render(nightstand(), "in", tmp_path)
    assert summary["overall"] == [24, 20, 31]
    assert summary["bodies"]["TOP"] == [-12, -10, 30, 12, 10, 31]
    assert summary["drawn_steps"] == 6
    assert [d["tool"] for d in summary["not_drawn"]] == ["add_round"]


def test_summary_in_mm(tmp_path):
    from solid_edge_mcp.preview.render import render
    _, summary = render(nightstand(), "mm", tmp_path)
    assert summary["overall"] == [609.6, 508, 787.4]


def test_nothing_to_draw_still_pictures(tmp_path):
    from solid_edge_mcp.preview.render import render
    sim = Sim(not_drawn=[{"n": 1, "tool": "loft", "label": "", "reason": "not drawn in the sketch"}])
    path, summary = render(sim, "mm", tmp_path)
    assert path.exists() and summary["bodies"] == {} and summary["overall"] is None


def test_inch_text():
    from solid_edge_mcp.preview.render import length_text
    assert length_text(24.5 * 25.4, "in") == '24 1/2"'
    assert length_text(24 * 25.4, "in") == '24"'
    assert length_text(0.0625 * 25.4, "in") == '1/16"'
    assert length_text(609.6, "mm") == "609.6 mm"


def test_prune_removes_old_only(tmp_path):
    from solid_edge_mcp.preview.render import prune
    old, new = tmp_path / "old.png", tmp_path / "new.png"
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    t = time.time() - 15 * 86400
    os.utime(old, (t, t))
    assert prune(tmp_path, days=14) == 1
    assert not old.exists() and new.exists()


def test_grid_steps_keep_labels_apart():
    from solid_edge_mcp.preview.render import _grid_steps
    k = 520 / (115 * 25.4)                       # px per mm: a 115" piece across a side view
    line, label = _grid_steps(k, "in")
    assert line * k >= 6 and label * k >= 40 and abs(label / line - round(label / line)) < 1e-9
    line, label = _grid_steps(800 / 600, "mm")   # a small 600 mm piece
    assert (line, label) == (25.0, 100.0)
    line, label = _grid_steps(800 / (24 * 25.4), "in")
    assert (line, label) == (25.4, 6 * 25.4)
