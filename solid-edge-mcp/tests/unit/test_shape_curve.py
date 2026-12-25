"""Flat B-spline curves: points, exact trimming and reversing, the section of a swept wall."""
import math

import pytest

from solid_edge_mcp.se import shape_curve as C

CUBIC = {"degree": 3, "poles": [[0, 0], [10, 30], [40, 35], [60, 5], [90, 20], [100, 0]],
         "knots": [0, 0, 0, 0, 0.3, 0.7, 1, 1, 1, 1], "weights": None}
QUARTER = {"degree": 2, "poles": [[10, 0], [10, 10], [0, 10]], "knots": [0, 0, 0, 1, 1, 1],
           "weights": [1, math.sqrt(0.5), 1]}


def test_ends_and_circle():
    assert C.point(CUBIC, 0) == [0, 0] and C.point(CUBIC, 1) == [100, 0]
    for t in (0, 0.2, 0.5, 0.9, 1):
        assert math.hypot(*C.point(QUARTER, t)) == pytest.approx(10, abs=1e-12)


@pytest.mark.parametrize("c", [CUBIC, QUARTER])
def test_trim_is_the_same_curve(c):
    part = C.trim(c, 0.21, 0.83)
    for i in range(11):
        t = 0.21 + 0.62 * i / 10
        assert math.dist(C.point(part, t), C.point(c, t)) < 1e-10


def test_closest_and_between():
    p, q = C.point(CUBIC, 0.25), C.point(CUBIC, 0.8)
    t, d = C.closest(CUBIC, p)
    assert t == pytest.approx(0.25, abs=1e-6) and d < 1e-6
    fwd, back = C.between(CUBIC, p, q), C.between(CUBIC, q, p)
    assert math.dist(fwd["poles"][0], p) < 1e-5 and math.dist(fwd["poles"][-1], q) < 1e-5
    assert math.dist(back["poles"][0], q) < 1e-5 and math.dist(back["poles"][-1], p) < 1e-5
    assert C.between(CUBIC, [0, 50], q) is None


def test_directrix_of_a_swept_wall():
    c = CUBIC
    ps = [[*p, z] for z in (0, 20) for p in c["poles"]]
    s = {"ou": 4, "ov": 2, "nu": 6, "nv": 2, "ku": c["knots"], "kv": [0, 0, 1, 1], "poles": ps, "w": None}
    assert C.directrix(s)["poles"] == c["poles"]
    turned = {"ou": 2, "ov": 4, "nu": 2, "nv": 6, "ku": [0, 0, 1, 1], "kv": c["knots"], "w": None,
              "poles": [[*p, z] for p in c["poles"] for z in (0, 20)]}
    assert C.directrix(turned)["degree"] == 3 and C.directrix(turned)["poles"] == c["poles"]
    ps[-1] = [100, 1, 20]
    assert C.directrix(s) is None
