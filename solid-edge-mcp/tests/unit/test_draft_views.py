"""Section / detail / component views and per-view body visibility: logic that runs without Solid Edge."""
from types import SimpleNamespace

import pytest

from solid_edge_mcp.se import draft_views as V


class Coll:
    def __init__(self, *objs):
        self._o = list(objs)

    @property
    def Count(self):
        return len(self._o)

    def Item(self, i):
        return self._o[i - 1]


class Member:
    def __init__(self, name, rng, ctype=7, shown=True):
        self.ComponentName, self.ComponentType, self.DisplayPart, self._rng = name, ctype, shown, rng

    def GetRange2d(self):
        return self._rng


class View:
    """A front view of a 2-body part at 1:10, sheet origin of the view's (0, 0) at (100, 100) mm."""

    def __init__(self, name="DrawingView 1", orient=4, bodies=None, scale=0.1):
        self.Name, self._orient, self.ScaleFactor = name, orient, scale
        self.bodies = bodies if bodies is not None else [
            Member("A", (-0.5, -0.3, 0.0, 0.3)), Member("B", (0.0, -0.3, 0.5, 0.3)),
            Member("Base", (-1.0, -1.0, 1.0, 1.0), ctype=11, shown=False)]
        self.ModelMembers = Coll(SimpleNamespace(ComponentType=1, ModelMembers=Coll(*self.bodies)))
        self.updates = 0

    def ViewOrientation(self):
        return (0.0,) * 6 + (self._orient,)

    def ViewToSheet(self, x, y):
        return (0.1 + x * self.ScaleFactor, 0.1 + y * self.ScaleFactor)

    def Update(self):
        self.updates += 1


def _sheet(name, views=(), section=0):
    return SimpleNamespace(Name=name, SectionType=section, DrawingViews=Coll(*views))


def _doc(*sheets, active=0):
    return SimpleNamespace(Name="D.dft", Sheets=Coll(*sheets), ActiveSheet=sheets[active])


# ---- find_view --------------------------------------------------------------------------------------------------
def test_find_view_by_name_and_by_orientation():
    f, t = View("DrawingView 1", 4), View("DrawingView 2", 1)
    doc = _doc(_sheet("MAIN", [f, t]))
    assert V.find_view(doc, "DrawingView 2")[1] is t
    assert V.find_view(doc, "front")[1] is f
    assert V.find_view(doc, "Top")[1] is t


def test_find_view_ambiguous_orientation_lists_candidates():
    doc = _doc(_sheet("MAIN", [View("DrawingView 1", 4), View("DrawingView 9", 4)]))
    with pytest.raises(ValueError, match="DrawingView 1.*DrawingView 9"):
        V.find_view(doc, "front")


def test_find_view_on_another_working_sheet_by_name():
    s = View("DrawingView 7", 4)
    doc = _doc(_sheet("MAIN", [View()]), _sheet("SECTION VIEWS", [s]))
    sh, v = V.find_view(doc, "DrawingView 7")
    assert v is s and sh.Name == "SECTION VIEWS"


def test_find_view_skips_background_sheets_and_names_views_when_missing():
    doc = _doc(_sheet("MAIN", [View()]), _sheet("Background", [View("DrawingView 5")], section=1))
    with pytest.raises(ValueError, match="DrawingView 1"):
        V.find_view(doc, "DrawingView 5")


# ---- outline / positions ---------------------------------------------------------------------------------------
def test_visible_outline_is_union_of_shown_bodies_on_the_sheet():
    v = View()
    assert V.visible_outline_mm(v) == pytest.approx((50.0, 70.0, 150.0, 130.0))
    v.bodies[0].DisplayPart = False
    assert V.visible_outline_mm(v) == pytest.approx((100.0, 70.0, 150.0, 130.0))


def test_model_offset_to_sheet_from_outline_corner():
    v = View()
    assert V.model_to_sheet(v, (250.0, 100.0)) == pytest.approx((75.0, 80.0))


# ---- set_bodies -------------------------------------------------------------------------------------------------
def test_set_bodies_only_hides_the_rest_and_updates():
    v = View()
    out = V.set_bodies(v, only=["B"])
    assert (v.bodies[0].DisplayPart, v.bodies[1].DisplayPart) == (False, True)
    assert out["shown"] == ["B"] and out["hidden"] == ["A"] and v.updates == 1


def test_set_bodies_unknown_name_lists_bodies_and_changes_nothing():
    v = View()
    with pytest.raises(ValueError, match=r"\['A', 'B'\]"):
        V.set_bodies(v, hide=["A", "Z"])
    assert v.bodies[0].DisplayPart is True and v.updates == 0


def test_set_bodies_needs_one_choice():
    with pytest.raises(ValueError, match="only"):
        V.set_bodies(View())


# ---- target sheet -----------------------------------------------------------------------------------------------
def test_target_sheet_existing_same_and_background():
    main, sec, bg = _sheet("MAIN"), _sheet("SECTION VIEWS"), _sheet("Main Sheet", section=1)
    doc = _doc(main, sec, bg)
    assert V.target_sheet(doc, None, main) is main
    assert V.target_sheet(doc, "section views", main) is sec
    with pytest.raises(ValueError, match="background"):
        V.target_sheet(doc, "Main Sheet", main)


# ---- apply_moves: all or nothing --------------------------------------------------------------------------------
class Placed:
    """A view whose box (metres) is centred on its origin, geometry w x h at scale 1, plus the 12.7 mm border."""

    def __init__(self, name, origin, geo=(1.0, 0.5), scale=0.1, fail_on=None):
        self.Name, self._o, self._geo, self.ScaleFactor, self._fail_on, self.calls = name, origin, geo, scale, fail_on, 0

    def GetOrigin(self):
        return self._o

    def SetOrigin(self, x, y):
        self.calls += 1
        if self._fail_on == self.calls:
            raise RuntimeError("COM busy")
        self._o = (x, y)

    def Range(self):
        w = self._geo[0] * self.ScaleFactor + 0.0127
        h = self._geo[1] * self.ScaleFactor + 0.0127
        return (self._o[0] - w / 2, self._o[1] - h / 2, self._o[0] + w / 2, self._o[1] + h / 2)


def test_apply_moves_moves_and_rescales():
    a = Placed("a", (0.2, 0.1))
    V.apply_moves({"a": a}, {"a": ((100.0, 50.0, 162.7, 87.7), 0.5)})
    assert a.ScaleFactor == pytest.approx(0.05)
    assert [round(c * 1000, 3) for c in a.Range()[:2]] == [100.0, 50.0]


def test_apply_moves_failure_puts_every_view_back():
    a, b = Placed("a", (0.2, 0.1)), Placed("b", (0.3, 0.1), fail_on=1)
    with pytest.raises(RuntimeError):
        V.apply_moves({"a": a, "b": b}, {"a": ((0.0, 0.0, 62.7, 37.7), 0.5), "b": ((70.0, 0.0, 132.7, 37.7), 0.5)})
    assert a.GetOrigin() == pytest.approx((0.2, 0.1)) and a.ScaleFactor == pytest.approx(0.1)
    assert b.ScaleFactor == pytest.approx(0.1)


# ---- add_section: arguments checked before anything is created -------------------------------------------------
class NoCut:
    def Add(self):
        raise AssertionError("a cutting plane was created")


def _section_doc():
    v = View()
    v.CuttingPlanes = NoCut()
    return _doc(_sheet("MAIN", [v])), v


def test_section_at_outside_outline_refused_before_any_change():
    doc, _ = _section_doc()     # outline 1000 x 600 mm (model)
    with pytest.raises(ValueError, match="1000"):
        V.add_section(None, doc, "front", cut="vertical", at=1200)


def test_section_at_in_inches_checked_in_inches():
    doc, _ = _section_doc()
    with pytest.raises(ValueError, match="23.6"):          # 600 mm = 23.6 in
        V.add_section(None, doc, "front", cut="horizontal", at=30, units="in")


def test_section_bad_cut_word_refused():
    doc, _ = _section_doc()
    with pytest.raises(ValueError, match="vertical"):
        V.add_section(None, doc, "front", cut="slanted")


# ---- add_detail: arguments checked before anything is created --------------------------------------------------
class NoDetail(Coll):
    def AddDetailView(self, *a):
        raise AssertionError("a detail view was created")


def _detail_doc():
    v = View()
    return SimpleNamespace(Name="D.dft", Sheets=Coll(s := SimpleNamespace(Name="MAIN", SectionType=0,
                                                                          DrawingViews=NoDetail(v))),
                           ActiveSheet=s), v


def test_detail_centre_outside_outline_refused():
    doc, _ = _detail_doc()
    with pytest.raises(ValueError, match="600"):
        V.add_detail(None, doc, "front", at=[100, 700], radius=50)


def test_detail_radius_must_be_positive():
    doc, _ = _detail_doc()
    with pytest.raises(ValueError, match="radius"):
        V.add_detail(None, doc, "front", at=[100, 100], radius=0)


def test_detail_default_scale_is_four_times_the_source():
    assert V.detail_scale(0.1, None) == pytest.approx(0.4)
    assert V.detail_scale(1 / 11, None) == pytest.approx(1 / 2.8)
    assert V.detail_scale(0.1, "1:2") == 0.5


# ---- add_component: bodies checked before a sheet is added -----------------------------------------------------
class NoAddSheet(Coll):
    def AddSheet(self, *a):
        raise AssertionError("a sheet was added")


def test_component_unknown_body_refused_before_a_sheet_is_added(tmp_path):
    fn = str(tmp_path / "P.par")
    part = SimpleNamespace(Name="P.par", FullName=fn, Type=1, Models=Coll(
        SimpleNamespace(Body=object(), BodyName="STONE"), SimpleNamespace(Body=object(), BodyName="CASE")))
    main = _sheet("MAIN")
    doc = SimpleNamespace(Name="D.dft", Sheets=NoAddSheet(main), ActiveSheet=main,
                          ModelLinks=Coll(SimpleNamespace(FileName=fn)))
    app = SimpleNamespace(Documents=Coll(part))
    with pytest.raises(ValueError, match=r"\['CASE', 'STONE'\]"):
        V.add_component(app, doc, ["MARBLE"])


# ---- cutting planes have no Delete: removed through the selection set (G58) -----------------------------------
class FakeSelectSet:
    def __init__(self):
        self.items, self.deleted = [], []

    def RemoveAll(self):
        self.items = []

    def Add(self, o):
        self.items.append(o)

    def Delete(self):
        self.deleted += self.items
        self.items = []

    @property
    def Count(self):
        return len(self.items)


def test_delete_cutting_plane_goes_through_the_selection_set():
    ss, cp = FakeSelectSet(), object()
    V.delete_cutting_plane(SimpleNamespace(SelectSet=ss), cp)
    assert ss.deleted == [cp] and ss.items == []


def test_result_reports_the_visible_outline_size():
    v = View()
    v.CaptionDisplayedTextPrimary = "SECTION A-A"
    v.Range = lambda: (0.0, 0.0, 0.1, 0.1)
    out = V._result(SimpleNamespace(Name="D.dft", Path=""), _sheet("S"), v, {})
    assert out["outline_mm"] == [1000.0, 600.0]


def test_outline_falls_back_to_the_view_box_without_body_ranges():
    v = View(bodies=[])                       # e.g. a detail view: no body ranges readable
    v.Range = lambda: (0.05, 0.07, 0.15 + 0.0127, 0.13 + 0.0127)    # sheet box incl. the 6.35 mm border
    v.SheetToView = lambda x, y: ((x - 0.1) / v.ScaleFactor, (y - 0.1) / v.ScaleFactor)
    assert V.outline_size_mm(v) == pytest.approx((1000.0, 600.0))


class Sheets(Coll):
    def AddSheet(self, name, section, before, after):
        s = SimpleNamespace(Name=name, SectionType=section, DrawingViews=Coll(), Background=None,
                            SheetSetup=SimpleNamespace(SheetSizeOption=33, SheetWidth=0.594, SheetHeight=0.42))
        self._o.append(s)
        return s


def test_new_target_sheet_takes_the_source_sheet_size_and_background():
    bg = SimpleNamespace(Name="Main Sheet")
    main = SimpleNamespace(Name="MAIN", SectionType=0, DrawingViews=Coll(), Background=bg,
                           SheetSetup=SimpleNamespace(SheetSizeOption=15, SheetWidth=0.4318, SheetHeight=0.2794))
    doc = SimpleNamespace(Name="D.dft", Sheets=Sheets(main), ActiveSheet=main)
    new = V.target_sheet(doc, "SECTIONS 2", main)
    u = new.SheetSetup
    assert (u.SheetSizeOption, u.SheetWidth, u.SheetHeight) == (15, 0.4318, 0.2794)
    assert new.Background is bg and new.Name == "SECTIONS 2"


def test_find_view_orientation_prefers_the_main_view_over_its_details():
    main, det = View("DrawingView 1", 4), View("DrawingView 2", 4)
    main.DrawingViewType, det.DrawingViewType = 1, 5
    doc = _doc(_sheet("MAIN", [main, det]))
    assert V.find_view(doc, "front")[1] is main


# ---- final review fixes ----------------------------------------------------------------------------------------
class GreedySelectSet(FakeSelectSet):
    """Add silently does nothing (the user's own selection would then be deleted)."""

    def __init__(self, users):
        super().__init__()
        self.items = list(users)

    def RemoveAll(self):
        pass

    def Add(self, o):
        pass

    @property
    def Count(self):
        return len(self.items)


def test_delete_cutting_plane_refuses_when_the_selection_is_not_just_the_plane():
    ss = GreedySelectSet(["user's face"])
    with pytest.raises(RuntimeError, match="selection"):
        V.delete_cutting_plane(SimpleNamespace(SelectSet=ss), object())
    assert ss.deleted == []


class CPs(Coll):
    pass


def test_remove_new_cutting_planes_rereads_and_checks_the_count():
    old, new = object(), object()
    cps = CPs(old, new)

    class SS(FakeSelectSet):
        @property
        def Count(self):
            return len(self.items)

        def Delete(self):
            for o in self.items:
                cps._o.remove(o)
            super().Delete()

    src = SimpleNamespace(CuttingPlanes=cps)
    assert V.remove_new_cutting_planes(SimpleNamespace(SelectSet=SS()), src, 1) == 1
    assert cps._o == [old]


def test_place_new_view_puts_moved_views_back_when_the_new_view_cannot_be_placed(monkeypatch):
    from solid_edge_mcp.se import draft
    monkeypatch.setattr(draft, "sheet_area", lambda sh: (0.0, 0.0, 400.0, 200.0))
    a = Placed("a", (0.140, 0.100), geo=(0.673, 0.873))
    b = Placed("b", (0.245, 0.100), geo=(0.673, 0.873))
    new = Placed("new", (0.0, 0.0), geo=(0.873, 0.873), fail_on=1)
    sh = SimpleNamespace(Name="S", DrawingViews=Coll(a, b, new), Dimensions=Coll())
    with pytest.raises(RuntimeError):
        V.place_new_view(sh, new, (0.0, 0.0))
    assert a.GetOrigin() == pytest.approx((0.140, 0.100)) and b.GetOrigin() == pytest.approx((0.245, 0.100))
    assert a.calls > 1            # it had been moved, then put back


def test_place_new_view_reports_dimensions_under_the_new_view(monkeypatch):
    from solid_edge_mcp.se import draft
    monkeypatch.setattr(draft, "sheet_area", lambda sh: (0.0, 0.0, 400.0, 200.0))
    new = Placed("new", (0.0, 0.0), geo=(0.373, 0.373))
    dim = SimpleNamespace(Name="Dim 1", Value=0.5, Range=lambda: (0.0, 0.0, 0.4, 0.2))
    sh = SimpleNamespace(Name="S", DrawingViews=Coll(new), Dimensions=Coll(dim))
    out = V.place_new_view(sh, new, (0.0, 0.0))
    assert out["dimensions_under_new_view"] == ["Dim 1"]


def test_place_new_view_reports_views_dragged_by_alignment(monkeypatch):
    from solid_edge_mcp.se import draft
    monkeypatch.setattr(draft, "sheet_area", lambda sh: (0.0, 0.0, 400.0, 200.0))
    src = Placed("src", (0.060, 0.100), geo=(0.673, 0.873))

    class Dragging(Placed):
        def SetOrigin(self, x, y):           # an aligned section drags its source along y
            dy = y - self._o[1]
            super().SetOrigin(x, y)
            src._o = (src._o[0], src._o[1] + dy)

    new = Dragging("new", (0.300, 0.100), geo=(0.373, 0.373))
    sh = SimpleNamespace(Name="S", DrawingViews=Coll(src, new), Dimensions=Coll())
    out = V.place_new_view(sh, new, (300.0, 30.0))
    dragged = [m for m in out["moved"] if m["view"] == "src"]
    assert dragged and "aligned" in dragged[0]["note"]


# ---- add_drawing_view / edit_drawing_view (round 3) ----------------------------------------------------------
def test_orientation_code():
    assert V.orientation_code("Front") == 4
    assert V.orientation_code("dimetric") == 17
    with pytest.raises(ValueError, match="trimetric"):
        V.orientation_code("sideways")


def test_shading_flags():
    assert V.shading_flags("gray") == (True, True)
    assert V.shading_flags("color") == (True, False)
    assert V.shading_flags("off") == (False, False)
    with pytest.raises(ValueError, match="off.*color.*gray"):
        V.shading_flags("pink")


def test_add_view_args():
    with pytest.raises(ValueError, match="edge"):
        V.check_add_args("auxiliary", view="front", orientation=None, edge=None, rect=None)
    with pytest.raises(ValueError, match="rect"):
        V.check_add_args("detail_rect", view="front", orientation=None, edge=None, rect=[5, 0, 5, 10])
    with pytest.raises(ValueError, match="orientation"):
        V.check_add_args("part", view=None, orientation=None, edge=None, rect=None)
    with pytest.raises(ValueError, match="part.*auxiliary.*detail_rect"):
        V.check_add_args("broken", view=None, orientation=None, edge=None, rect=None)
    V.check_add_args("detail_rect", view="front", orientation=None, edge=None, rect=[0, 0, 5, 10])


def test_edit_view_delete_alone():
    with pytest.raises(ValueError, match="delete"):
        V.check_edit_args(delete=True, scale="1:4")
    V.check_edit_args(delete=True)
    with pytest.raises(ValueError, match="nothing"):
        V.check_edit_args(delete=False)
