"""Final-review fixes for the drawing edit tools (0.18.0): each test reproduces one finding (no Solid Edge)."""
from types import SimpleNamespace

import pytest

from solid_edge_mcp.se import draft, draft_2d, draft_blocks, draft_dimension, draft_edges, draft_items, draft_sheets
from solid_edge_mcp.se import draft_views as V


class Coll:
    def __init__(self, objs=()):
        self._o = list(objs)

    @property
    def Count(self):
        return len(self._o)

    def Item(self, i):
        return self._o[i - 1]


def sheet(name, section=0, **colls):
    s = SimpleNamespace(Name=name, SectionType=section, DrawingViews=Coll())
    for k, v in colls.items():
        setattr(s, k, v)
    return s


def doc_of(*sheets, active=None):
    return SimpleNamespace(Sheets=Coll(sheets), ActiveSheet=active or sheets[0], Name="Draft1")


APP = SimpleNamespace(DisplayAlerts=True)


# 1. background sheets refused everywhere (named or active)
def test_named_background_sheet_refused():
    d = doc_of(sheet("Sheet1"), sheet("Background A", 1))
    with pytest.raises(ValueError, match="background"):
        draft._sheet(d, "Background A")


def test_active_background_sheet_refused():
    bg = sheet("Background A", 1)
    d = doc_of(sheet("Sheet1"), bg, active=bg)
    with pytest.raises(ValueError, match="working sheet"):
        draft._sheet(d, None)
    with pytest.raises(ValueError, match="working sheet"):
        draft_items.items_sheet(d, None)


# 2. items placed inside a view are listed
def test_view_items_listed():
    ln = SimpleNamespace(Key="7", Name="Line2d 7", Range=lambda: (0.0, 0.0, 0.01, 0.01))
    v = SimpleNamespace(Name="Front 1", Sheet=sheet("vs", 2, Lines2d=Coll([ln])))
    s = sheet("Sheet1")
    s.DrawingViews = Coll([v])
    out = draft_items.draft_extras(doc_of(s), ["blocks"])
    assert [x["id"] for x in out["sheet_items"][0]["view_items"]["Front 1"]] == ["line:7"]


# 2b. get_draft_info sheet= lists one working sheet (case ignored); unknown / background names refused
def test_draft_extras_sheet_filter():
    ln = SimpleNamespace(Key="7", Name="Line2d 7", Range=lambda: (0.0, 0.0, 0.01, 0.01))
    a, b = sheet("MAIN VIEWS", Lines2d=Coll([ln])), sheet("SECTIONS", Lines2d=Coll([ln]))
    d = doc_of(a, b, sheet("Background A", 1))
    name = draft_items.match_sheet(d, "main views")
    assert name == "MAIN VIEWS"
    out = draft_items.draft_extras(d, ["blocks"], sheet=name)
    assert [s["sheet"] for s in out["sheet_items"]] == ["MAIN VIEWS"]
    assert draft_items.match_sheet(d, None) is None
    with pytest.raises(ValueError, match="Working sheets"):
        draft_items.match_sheet(d, "Background A")
    with pytest.raises(ValueError, match="no working sheet"):
        draft_items.match_sheet(d, "NOPE")


def test_dimension_details_drop_empty_fields():
    dim = SimpleNamespace(DimensionType=None, Value=0.0254, PrefixString="", SuffixString=None,
                          OverrideString="", Style=SimpleNamespace(Name="S"), TextScale=1.5)
    out = draft_items._dimension(dim, 25.4)
    assert out["value"] == 1.0 and out["style"] == "S"
    assert "override" not in out and "prefix" not in out and "suffix" not in out


# 3. a failed library placement removes the blocks it imported
class Blocks:
    def __init__(self, names):
        self.names = list(names)

    @property
    def Count(self):
        return len(self.names)

    def Item(self, i):
        name = self.names[i - 1] if isinstance(i, int) else i
        return SimpleNamespace(Name=name, Delete=lambda n=name: self.names.remove(n))

    def AddBlockByFile(self, path):
        self.names += ["lib", "LABEL", "ARROW"]


def test_library_import_rolled_back_on_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(draft_blocks, "CACHE", tmp_path / "cache.json")
    lib = tmp_path / "lib.dft"
    lib.write_bytes(b"x")
    d = doc_of(sheet("Sheet1"))
    d.Blocks = Blocks(["OWN"])
    with pytest.raises(ValueError, match="no block 'Typo'"):
        draft_blocks.place_blocks(APP, d, "Typo", library=str(lib), place_mm=[10, 10])
    assert d.Blocks.names == ["OWN"]


# 4. draw_2d on a sheet refuses units it would ignore
def test_draw_2d_sheet_refuses_inches():
    with pytest.raises(ValueError, match="sheet mm"):
        draft_2d.draw_2d(APP, object(), [{"type": "rect", "points": [[1, 1], [3, 2]]}], units="in")


# 5. vertical= that contradicts two parallel edges is refused
def test_vertical_contradicting_parallel_edges():
    vertical_lines = [(None, 0, 0, 0, 10), (None, 5, 0, 5, 10)]          # a gap along x = horizontal dimension
    with pytest.raises(ValueError, match="vertical"):
        draft_dimension.check_vertical(vertical_lines, True)
    draft_dimension.check_vertical(vertical_lines, False)
    draft_dimension.check_vertical(vertical_lines, None)


# 6. ambiguous / far-off position picks are refused
BOX = [{"body": "A", "kind": "line", "start_mm": s, "end_mm": e} for s, e in
       (((0, 0), (100, 0)), ((0, 20), (100, 20)), ((0, 0), (0, 20)), ((100, 0), (100, 20)))]


def test_at_on_a_corner_is_ambiguous():
    with pytest.raises(ValueError, match="ambiguous"):
        draft_edges.choose_edge(BOX, {"at": [0, 0]}, (0, 0), 1.0)


def test_at_far_from_every_edge_is_refused():
    with pytest.raises(ValueError, match="nearest edge"):
        draft_edges.choose_edge(BOX, {"at": [50, 400]}, (0, 0), 1.0)


# 7. edit_drawing_view(to_sheet=new) puts everything back when placing fails
def test_move_to_new_sheet_rolled_back(monkeypatch):
    log = []
    src = sheet("Sheet1")
    new = sheet("NEW")
    new.Delete = lambda: log.append("new deleted")
    v = SimpleNamespace(Name="Front 1", Sheet=src, origin=(0.1, 0.2))
    v.GetOrigin = lambda: v.origin
    v.SetOrigin = lambda x, y: setattr(v, "origin", (x, y))
    d = doc_of(src)
    monkeypatch.setattr(V, "find_view", lambda doc, view, sheet=None: (src, v))
    monkeypatch.setattr(V, "target_sheet", lambda doc, name, s: new)
    monkeypatch.setattr(V, "_area_center", lambda s: (0, 0))

    def no_room(*a, **k):
        v.origin = (9, 9)
        raise ValueError("No room")
    monkeypatch.setattr(V, "place_new_view", no_room)
    with pytest.raises(ValueError, match="No room"):
        V.edit_view(APP, d, "Front 1", to_sheet="NEW")
    assert v.Sheet is src and v.origin == (0.1, 0.2) and log == ["new deleted"]


# 8. capture_drawing never switches sheets on a drawing the server may not change
def test_capture_other_sheet_needs_permission():
    d = doc_of(sheet("A"), sheet("B"))
    with pytest.raises(ValueError, match="active sheet"):
        draft_sheets.capture(d, "B", may_switch=False)
