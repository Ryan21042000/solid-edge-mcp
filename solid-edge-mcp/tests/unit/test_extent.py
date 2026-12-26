"""The box of a body whose crowned face reaches farthest in its middle (gotchas G97)."""
import numpy as np
import pytest

from solid_edge_mcp.se import extent


class Dome:
    """A 1 x 1 m block, 0.5 high, with a crown of 0.1 on top. Solid Edge's exact range sees only the edges."""
    Volume, IsVoid, Count = 0.5, False, 1

    def __init__(self, lie=0.02, top=0.6):
        self.lie, self.top, self.looked = lie, top, 0
        self.Shells = self

    def height(self, x, y):
        return 0.5 + (self.top - 0.5) * (1 - (2 * x - 1.1) ** 2) * (1 - (2 * y - 0.9) ** 2)

    def Faces(self, _kind):
        return self

    def Item(self, _i):
        return self

    def GetExactRange(self, *_):
        return (0.0, 0.0, 0.0), (1.0, 1.0, self.top - self.lie)

    def GetRange(self, *_):
        return (0.0, 0.0, 0.0), (1.0, 1.0, self.top + (0.05 if self.lie else 0.0))

    def GetParamRange(self, *_):
        return (0.0, 0.0), (1.3, 1.0)                        # the surface runs on past the face

    def GetPointAtParam(self, n, uv, _):
        self.looked += 1
        q = np.reshape(uv, (-1, 2))
        beyond = np.maximum(q[:, 0] - 1, 0) * 3              # and climbs there
        return uv, np.c_[q, self.height(q[:, 0], q[:, 1]) + beyond].ravel().tolist()

    def IsPointInside(self, p):
        return 0 < p[0] < 1 and 0 < p[1] < 1 and 0 < p[2] < self.height(p[0], p[1])


@pytest.fixture(autouse=True)
def nothing_known(monkeypatch):
    monkeypatch.setattr(extent, "_seen", {})


def test_the_top_of_a_crown_counts():
    d = Dome()
    lo, hi = extent.box(d)
    assert lo == [0.0, 0.0, 0.0] and hi[:2] == [1.0, 1.0]
    assert hi[2] == pytest.approx(0.6, abs=1e-6)
    n = d.looked
    assert extent.box(d) == (lo, hi) and d.looked == n       # asked again: from memory


def test_a_flat_body_is_not_looked_at():
    d = Dome(lie=0.0)
    assert extent.box(d)[1] == [1.0, 1.0, 0.6] and not d.looked


def test_the_exact_range_stays_when_nothing_lies_past_it():
    d = Dome()
    d.IsPointInside = lambda p: False
    assert extent.box(d)[1][2] == pytest.approx(0.58)


def test_without_an_exact_range_the_other_one():
    d = Dome()
    d.GetExactRange = lambda *_: None
    assert extent.box(d)[1][2] == pytest.approx(0.65)
