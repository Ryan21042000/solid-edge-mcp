"""Holes through a body that is thinner than its box where they go (an L, a groove): the check knows how much material there is."""
from types import SimpleNamespace as NS

import pytest

from solid_edge_mcp.se import design


@pytest.mark.parametrize("solid,length", [([(0, 100)], 100), ([(0, 18.3)], 18.3), ([(82, 100)], 18), ([(0, 20), (70, 100)], 50), ([], 0)])
def test_length_inside(solid, length):
    assert design._length_inside(lambda t: any(a <= t <= b for a, b in solid), 0, 100) == pytest.approx(length, abs=1e-3)


def body(faces, inside):
    shell = NS(IsVoid=False, IsPointInside=inside)
    return NS(Body=NS(Faces=lambda k: NS(Count=faces), Shells=NS(Count=1, Item=lambda i: shell)))


def test_a_step_counts_as_air_only_for_through_holes():
    ell = lambda p: p[2] < 0.018 or p[0] < 0.018                                                                    # noqa: E731
    s = {"m": body(8, ell), "axis": 2, "span": (0.0, 100.0), "depth_mm": 100.0, "centers": [(50.0, 20.0), (9.0, 20.0)], "through": True}
    assert design._air(s) == pytest.approx(82, abs=1e-3)
    assert design._air({**s, "through": False}) == 0
    assert design._air({**s, "m": body(6, ell)}) == 0        # a plain box is its own box


def test_a_blind_hole_on_a_curved_face_starts_lower_than_the_box():
    dome = body(1, lambda p: p[2] < 0.094)
    dome.Body.Faces = lambda k: NS(Count=1, Item=lambda i: NS(Geometry=NS(Type=99)))
    s = {"m": dome, "axis": 2, "span": (80.0, 100.0), "depth_mm": 20.0, "centers": [(30.0, 0.0)], "through": False}
    assert design._air(s) == pytest.approx(6, abs=1e-3)
