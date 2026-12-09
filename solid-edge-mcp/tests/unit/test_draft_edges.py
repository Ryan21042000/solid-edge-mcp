"""Edge picking for the drawing edit tools (spec R3): pure choice logic, no Solid Edge."""
import pytest

from solid_edge_mcp.se import draft_edges as de


def line(body, x1, y1, x2, y2):
    return {"body": body, "kind": "line", "start_mm": (x1, y1), "end_mm": (x2, y2)}


def circle(body, cx, cy, r):
    return {"body": body, "kind": "circle", "center_mm": (cx, cy), "radius_mm": r}


# A box APRON 100 x 20 at (0, 0), a LEG 10 x 50 at (200, 0), a hole in APRON.
EDGES = [
    line("APRON", 0, 0, 100, 0), line("APRON", 0, 20, 100, 20),
    line("APRON", 0, 0, 0, 20), line("APRON", 100, 0, 100, 20),
    line("LEG", 200, 0, 210, 0), line("LEG", 200, 50, 210, 50),
    line("LEG", 200, 0, 200, 50), line("LEG", 210, 0, 210, 50),
    circle("APRON", 50, 10, 4),
]


def test_side_picks_outermost_line_case_insensitive():
    assert de.choose_edge(EDGES, {"body": "apron", "side": "bottom"}, (0, 0), 1.0) == 0
    assert de.choose_edge(EDGES, {"body": "APRON", "side": "top"}, (0, 0), 1.0) == 1
    assert de.choose_edge(EDGES, {"body": "Leg", "side": "right"}, (0, 0), 1.0) == 7


def test_at_picks_nearest_edge_in_units():
    # origin (200, 0) mm; at = [0.1, 1.0] in = (2.54, 25.4) mm -> nearest = LEG's left side (x = 200)
    assert de.choose_edge(EDGES, {"at": [0.1, 1.0]}, (200, 0), 25.4) == 6


def test_at_can_pick_a_circle():
    assert de.choose_edge(EDGES, {"at": [54, 10]}, (0, 0), 1.0) == 8


def test_unknown_body_lists_the_bodies():
    with pytest.raises(ValueError, match="APRON.*LEG"):
        de.choose_edge(EDGES, {"body": "TOP", "side": "top"}, (0, 0), 1.0)


def test_side_without_straight_edge_refused():
    only_circle = [circle("KNOB", 0, 0, 5)]
    with pytest.raises(ValueError, match="no straight"):
        de.choose_edge(only_circle, {"body": "KNOB", "side": "left"}, (0, 0), 1.0)


def test_tie_takes_the_longer_edge():
    edges = [line("A", 0, 0, 10, 0), line("A", 20, 0.03, 80, 0.03), line("A", 0, 5, 80, 5)]
    assert de.choose_edge(edges, {"body": "A", "side": "bottom"}, (0, 0), 1.0) == 1


def test_bad_specs_refused():
    for spec in ({}, {"body": "APRON"}, {"body": "APRON", "side": "front"}, {"at": [1]}, {"at": [1, 2], "body": "A"}):
        with pytest.raises(ValueError):
            de.choose_edge(EDGES, spec, (0, 0), 1.0)


def test_side_edges_lists_bodies_and_sides():
    s = de.side_edges(EDGES)
    assert s == {"APRON": ["bottom", "left", "right", "top"], "LEG": ["bottom", "left", "right", "top"]}
