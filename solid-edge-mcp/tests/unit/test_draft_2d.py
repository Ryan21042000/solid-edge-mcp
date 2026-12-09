"""draw_2d shape rules (no Solid Edge)."""
import pytest

from solid_edge_mcp.se import draft_2d as G


def test_rect_is_four_lines():
    prims = G.primitives({"type": "rect", "points": [[0, 0], [10, 5]]})
    assert [p[0] for p in prims] == ["line"] * 4
    assert prims[0][1] == (0, 0, 10, 0)


def test_polyline_and_closed():
    assert len(G.primitives({"type": "polyline", "points": [[0, 0], [1, 0], [1, 1]]})) == 2
    assert len(G.primitives({"type": "polyline", "points": [[0, 0], [1, 0], [1, 1]], "closed": True})) == 3


def test_circle_and_arc():
    assert G.primitives({"type": "circle", "center": [5, 5], "radius": 2}) == [("circle", (5, 5, 2))]
    assert G.primitives({"type": "arc", "center": [0, 0], "start": [1, 0], "end": [0, 1]}) == \
        [("arc", (0, 0, 1, 0, 0, 1))]


@pytest.mark.parametrize("bad,msg", [
    ({"type": "line", "points": [[0, 0]]}, "2 points"),
    ({"type": "rect", "points": [[0, 0], [0, 5]]}, "rect"),
    ({"type": "circle", "center": [0, 0], "radius": 0}, "radius"),
    ({"type": "arc", "center": [0, 0], "start": [1, 0]}, "end"),
    ({"type": "spline", "points": []}, "line.*rect.*polyline.*circle.*arc"),
])
def test_bad_shapes(bad, msg):
    with pytest.raises(ValueError, match=msg):
        G.primitives(bad)


def test_fill_needs_style_and_at():
    with pytest.raises(ValueError, match="style.*at"):
        G.check_fill({"style": "ANSI31"})
    G.check_fill({"style": "ANSI31", "at": [1, 1]})
    G.check_fill(None)
