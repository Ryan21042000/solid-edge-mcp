"""Colors: a new face style takes its ambient color from the color, not Solid Edge's white (which washes it out)."""
from types import SimpleNamespace

import pytest

from solid_edge_mcp.se import appearance


class Styles:
    def __init__(self, *items):
        self.items = list(items)

    @property
    def Count(self):
        return len(self.items)

    def Item(self, i):
        return self.items[i - 1]

    def Add(self, name, parent):
        self.items.append(SimpleNamespace(StyleName=name, AmbientRed=1.0, AmbientGreen=1.0, AmbientBlue=1.0))
        return self.items[-1]


def _ambient(st):
    return [st.AmbientRed, st.AmbientGreen, st.AmbientBlue]


def test_a_new_color_is_not_washed_out():
    doc = SimpleNamespace(FaceStyles=Styles())
    st = appearance._rgb_style(doc, [102, 51, 0])
    assert (st.DiffuseRed, st.DiffuseGreen, st.DiffuseBlue) == (0.4, 0.2, 0.0)
    assert _ambient(st) == pytest.approx([0.34, 0.17, 0.0])
    assert appearance._rgb_style(doc, [102, 51, 0]) is st and doc.FaceStyles.Count == 1


def test_an_old_pale_style_is_put_right_and_an_edited_one_kept():
    pale = SimpleNamespace(StyleName="RGB 102 51 0", AmbientRed=1.0, AmbientGreen=1.0, AmbientBlue=1.0)
    own = SimpleNamespace(StyleName="RGB 0 0 255", AmbientRed=0.2, AmbientGreen=0.1, AmbientBlue=1.0)
    doc = SimpleNamespace(FaceStyles=Styles(pale, own))
    assert _ambient(appearance._rgb_style(doc, [102, 51, 0])) == pytest.approx([0.34, 0.17, 0.0])
    assert _ambient(appearance._rgb_style(doc, [0, 0, 255])) == [0.2, 0.1, 1.0]
