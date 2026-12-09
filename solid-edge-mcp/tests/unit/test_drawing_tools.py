"""new_drawing / add_drawing_views logic that runs without Solid Edge (fake COM objects)."""
from types import SimpleNamespace

import pytest

from solid_edge_mcp.se import draft


class Coll:
    def __init__(self, *objs):
        self._o = list(objs)

    @property
    def Count(self):
        return len(self._o)

    def Item(self, i):
        return self._o[i - 1]


def _part(folder, name="A100.par"):
    return SimpleNamespace(Name=name, Path=str(folder), FullName=str(folder / name), Type=1)


def _draft(name, links=()):
    return SimpleNamespace(Name=name, Path="", FullName=name, Type=2,
                           ModelLinks=Coll(*[SimpleNamespace(FileName=f) for f in links]))


def test_existing_drawing_open_draft_links_part(tmp_path):
    part = _part(tmp_path)
    app = SimpleNamespace(Documents=Coll(part, _draft("Draft1", [part.FullName.upper()])))
    assert draft.existing_drawing(app, part) == {"source": "open", "document": "Draft1"}


def test_existing_drawing_file_beside_part(tmp_path):
    part = _part(tmp_path)
    (tmp_path / "A100.dft").write_text("x")
    app = SimpleNamespace(Documents=Coll(part, _draft("Draft1", [str(tmp_path / "other.par")])))
    assert draft.existing_drawing(app, part) == {"source": "file", "path": str(tmp_path / "A100.dft")}


def test_no_existing_drawing(tmp_path):
    part = _part(tmp_path)
    app = SimpleNamespace(Documents=Coll(part))
    assert draft.existing_drawing(app, part) is None


def test_new_drawing_refuses_unsaved_part():
    part = SimpleNamespace(Name="Part4", Path="", FullName="Part4", Type=1)
    with pytest.raises(ValueError, match="Save the part first"):
        draft.new_drawing(SimpleNamespace(Documents=Coll(part)), part, "Draft.dft")


def test_new_drawing_refuses_non_part(tmp_path):
    asm = SimpleNamespace(Name="A.asm", Path=str(tmp_path), FullName=str(tmp_path / "A.asm"), Type=3)
    with pytest.raises(ValueError, match="part"):
        draft.new_drawing(SimpleNamespace(Documents=Coll(asm)), asm, "Draft.dft")


def test_new_drawing_reports_existing_without_creating(tmp_path):
    part = _part(tmp_path)
    (tmp_path / "A100.dft").write_text("x")
    app = SimpleNamespace(Documents=Coll(part))   # no Documents.Add: creating would raise AttributeError
    out = draft.new_drawing(app, part, "Draft.dft")
    assert out["created"] is False and out["existing_drawing"]["source"] == "file"


def test_pick_link_single_and_by_name():
    one = _draft("Draft1", [r"C:\x\A100.par"])
    assert draft.pick_link(one, None).FileName == r"C:\x\A100.par"
    two = _draft("Draft2", [r"C:\x\A100.par", r"C:\x\B200.par"])
    assert draft.pick_link(two, "b200.par").FileName == r"C:\x\B200.par"


def test_pick_link_several_without_model_lists_them():
    two = _draft("Draft2", [r"C:\x\A100.par", r"C:\x\B200.par"])
    with pytest.raises(ValueError, match="B200.par"):
        draft.pick_link(two, None)


def test_pick_link_none_points_to_new_drawing():
    with pytest.raises(ValueError, match="new_drawing"):
        draft.pick_link(_draft("Draft3"), None)



class _Member:
    def __init__(self):
        self.log = []

    def __setattr__(self, name, v):
        if name != "log":
            self.log.append((name, v))
        object.__setattr__(self, name, v)


class _View:
    def __init__(self):
        self.member = _Member()
        self.ModelMembers = Coll(self.member)
        self.updates = 0

    def Update(self):
        self.updates += 1


def test_hidden_edges_both_flags_toggled_then_updated():   # G56: stale False flags must be re-set
    v = _View()
    draft.set_hidden_edges(v, show=False)
    one_round = [("ShowHiddenEdges", True), ("ShowHiddenEdges", False),
                 ("ShowEdgesHiddenByOtherParts", True), ("ShowEdgesHiddenByOtherParts", False)]
    assert v.member.log == one_round * 2 and v.updates == 2
    draft.set_hidden_edges(v, show=True)
    assert v.member.ShowHiddenEdges is True and v.member.ShowEdgesHiddenByOtherParts is True and v.updates == 4



def test_view_info_lists_cutting_planes_and_their_section_views():
    sec = SimpleNamespace(Name="DrawingView 9")
    cps = Coll(SimpleNamespace(CaptionDisplayedText="A", SectionView=sec),
               SimpleNamespace(CaptionDisplayedText="B", SectionView=None))
    v = SimpleNamespace(Name="DrawingView 1", CuttingPlanes=cps)
    info = draft._view_info(v)
    assert info["cutting_planes"] == [{"caption": "A", "section_view": "DrawingView 9"},
                                      {"caption": "B", "section_view": None}]
