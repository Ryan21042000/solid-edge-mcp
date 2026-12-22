"""mirror_part's box maths and the second model link of a drawing (no Solid Edge)."""
from types import SimpleNamespace as NS

import pytest

from solid_edge_mcp.se import draft
from solid_edge_mcp.se.mirror_part import match, mirrored

LEG = ([-800.0, -205.0, -711.0], [-750.0, 277.0, -38.0], 9000.0)
DOOR = ([190.0, -205.0, -622.0], [800.0, -186.0, -38.0], 6600.0)


def test_mirrored_flips_one_axis_and_swaps_min_max():
    out = mirrored({"LEG": LEG}, 0)
    assert out["LEG"] == ([750.0, -205.0, -711.0], [800.0, 277.0, -38.0], 9000.0)
    assert mirrored({"LEG": LEG}, 0, 100.0)["LEG"][0][0] == 950.0
    assert mirrored(mirrored({"LEG": LEG}, 1), 1)["LEG"] == LEG
    assert LEG[0][0] == -800.0          # the input is not changed


def test_match_pairs_renamed_bodies_and_reports_the_rest():
    ok = match({"LEG": LEG, "Design Body_14": DOOR}, {"LEG": LEG, "Design Body_3": DOOR})
    assert ok == {"matched": 2, "missing": [], "unexpected": [], "renamed": {"Design Body_14": "Design Body_3"}}
    bad = match({"LEG": LEG}, {"LEG": DOOR})
    assert bad["missing"] == ["LEG"] and bad["unexpected"] == ["LEG"]


def test_match_prefers_the_same_name_for_identical_bodies():
    assert match({"A": LEG, "B": LEG}, {"B": LEG, "A": LEG})["renamed"] == {}


class _Col(list):
    @property
    def Count(self):
        return len(self)

    def Item(self, i):
        return self[i - 1]

    def Add(self, path):
        self.append(NS(FileName=path))
        return self[-1]


def _draft_with(links, docs):
    return NS(Documents=_Col(docs)), NS(Name="D.dft", ModelLinks=_Col(NS(FileName=x) for x in links))


PART = next(iter(draft.PART_TYPES))


def test_pick_link_links_a_second_open_part():
    second = NS(Type=PART, Name="A-OPP.par", FullName=r"C:\x\A-OPP.par", Path=r"C:\x")
    app, doc = _draft_with([r"C:\x\A.par"], [second])
    assert draft.pick_link(doc, "A.par", app).FileName == r"C:\x\A.par" and doc.ModelLinks.Count == 1
    assert draft.pick_link(doc, "a-opp.par", app).FileName == second.FullName and doc.ModelLinks.Count == 2


def test_pick_link_refuses_unknown_and_unsaved_models():
    app, doc = _draft_with([r"C:\x\A.par"], [NS(Type=PART, Name="Part2", FullName="Part2", Path="")])
    with pytest.raises(ValueError, match="A.par"):
        draft.pick_link(doc, "nope.par", app)
    with pytest.raises(ValueError, match="never been saved"):
        draft.pick_link(doc, "Part2", app)
    assert doc.ModelLinks.Count == 1
