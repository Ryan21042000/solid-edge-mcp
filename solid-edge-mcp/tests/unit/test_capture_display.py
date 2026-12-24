"""capture_view display mode, bodies shown / hidden for one shot, show_bodies (fake COM objects, no Solid Edge)."""
import pytest

from solid_edge_mcp.core import safety
from solid_edge_mcp.se import design
from solid_edge_mcp.se import document as d
from solid_edge_mcp.se import part as se_part


class _App:
    """Counts redraws like Solid Edge: one per switch while the screen is on, one when it is turned on again."""

    def __init__(self):
        self._on, self.redraws, self.refuse_on = True, 0, 0

    @property
    def ScreenUpdating(self):   # noqa: N802
        return self._on

    @ScreenUpdating.setter
    def ScreenUpdating(self, value):   # noqa: N802
        if value and self.refuse_on:
            self.refuse_on -= 1
            raise RuntimeError("busy")
        self.redraws += bool(value) and not self._on
        self._on = value


class _Body:
    app = None

    def __init__(self, visible=True):
        self._visible = visible

    @property
    def Visible(self):   # noqa: N802
        return self._visible

    @Visible.setter
    def Visible(self, value):   # noqa: N802
        self._visible = value
        self.app.redraws += self.app.ScreenUpdating


class _Model:
    def __init__(self, name, visible=True):
        self.BodyName = name
        self.Body = _Body(visible)


class _View:
    def __init__(self, log, models):
        self.log, self.models = log, models
        self.RenderModeType = 3

    def GetCamera(self):
        return tuple(range(11))

    def SetCamera(self, *a):
        self.log.append("camera")

    def Fit(self):
        pass

    def ApplyNamedView(self, n):
        pass

    def SaveAsImage(self, path, w, h):
        assert self.doc.Application.ScreenUpdating, "wireframe / hidden-line pictures come out wrong while paused"
        self.log.append(("shot", self.RenderModeType, {m.BodyName: m.Body.Visible for m in self.models},
                         [p.Visible for p in self.doc.profiles]))
        open(path, "wb").close()


class _Windows:
    Count = 1

    def __init__(self, view):
        self._w = type("W", (), {"View": view})()

    def Item(self, i):
        return self._w


class _Coll:
    def __init__(self, things):
        self._t = things
        self.Count = len(things)

    def Item(self, i):
        return self._t[i - 1]


class _Doc:
    Type = 1
    Name = FullName = "Fake.par"

    def __init__(self, models):
        self.log = []
        self.Application = _App()
        self.models = models
        self.Windows = _Windows(_View(self.log, models))
        self.Windows.Item(1).View.doc = self
        self.profiles = [_Body(True), _Body(False), _Body(True)]
        for b in [m.Body for m in models] + self.profiles:
            b.app = self.Application
        ps = type("PS", (), {"Profiles": _Coll(self.profiles)})()
        self.ProfileSets = _Coll([ps])


@pytest.fixture
def doc(monkeypatch, tmp_path):
    models = [_Model("Top"), _Model("Side"), _Model("Shelf", visible=False)]
    monkeypatch.setattr(d, "DEFAULT_SCRATCH", tmp_path)
    monkeypatch.setattr(d, "_design_models", lambda doc: doc.models)
    return _Doc(models)


def test_bad_display_rejected():
    with pytest.raises(ValueError, match="Unknown display"):
        d._check_capture_args("xray", None, None)


def test_hide_and_show_only_exclusive():
    with pytest.raises(ValueError, match="not both"):
        d._check_capture_args("current", ["A"], ["B"])


def test_wireframe_then_restored(doc):
    out = d.capture_view(doc, view="current", fit=False, display="wireframe")
    shot = [e for e in doc.log if e[0] == "shot"][0]
    assert shot[1] == d.DISPLAY_MODES["wireframe"]
    assert doc.Windows.Item(1).View.RenderModeType == 3
    assert out["display_restored"] is True


def test_hide_bodies_for_shot_only(doc):
    out = d.capture_view(doc, view="current", fit=False, hide_bodies=["top", "Nope"])
    shot = [e for e in doc.log if e[0] == "shot"][0]
    assert shot[2] == {"Top": False, "Side": True, "Shelf": False}
    assert {m.BodyName: m.Body.Visible for m in doc.models} == {"Top": True, "Side": True, "Shelf": False}
    assert out["not_found"] == ["nope"] and out["bodies_restored"] is True


def test_show_only(doc):
    out = d.capture_view(doc, view="current", fit=False, show_only=["Shelf"])
    shot = [e for e in doc.log if e[0] == "shot"][0]
    assert shot[2] == {"Top": False, "Side": False, "Shelf": True}
    assert doc.models[2].Body.Visible is False
    assert sorted(out["hidden_in_capture"]) == ["Side", "Top"]


def test_hide_sketches_for_shot_only(doc):
    out = d.capture_view(doc, view="current", fit=False, display="wireframe", hide_sketches=True)
    shot = [e for e in doc.log if e[0] == "shot"][0]
    assert shot[3] == [False, False, False]
    assert [p.Visible for p in doc.profiles] == [True, False, True]
    assert out["sketches_hidden_in_capture"] == 2 and out["sketches_restored"] is True


def test_sketches_untouched_by_default(doc):
    out = d.capture_view(doc, view="current", fit=False, display="wireframe")
    shot = [e for e in doc.log if e[0] == "shot"][0]
    assert shot[3] == [True, False, True] and "sketches_hidden_in_capture" not in out


def test_drawing_capture_fits_the_paper_not_all_items():
    from solid_edge_mcp.se import draft_sheets as ds
    calls = []

    class Win:
        def FitEx(self, opt):   # noqa: N802
            calls.append(("FitEx", opt))

        def Fit(self):   # noqa: N802
            calls.append(("Fit",))
    ds.fit_sheet(Win())
    assert calls == [("FitEx", ds.IG_FIT_SHEET)] and ds.IG_FIT_SHEET == 4

    class Old:
        def FitEx(self, opt):   # noqa: N802
            raise RuntimeError("no FitEx")

        def Fit(self):   # noqa: N802
            calls.append(("Fit",))
    calls.clear()
    ds.fit_sheet(Old())
    assert calls == [("Fit",)]


# ---- bodies / sketches switched behind a paused screen: ONE redraw, not one per body (gotchas G83) --------------
def _seen(part):
    return {m.BodyName for m in part.models if m.Body.Visible}


def _shot(part):
    return {name for name, on in next(e for e in part.log if e[0] == "shot")[2].items() if on}


@pytest.fixture
def part(monkeypatch, tmp_path):
    monkeypatch.setattr(d, "DEFAULT_SCRATCH", tmp_path)
    monkeypatch.setattr(safety.time, "sleep", lambda s: None)
    for module in (d, se_part):
        monkeypatch.setattr(module, "_design_models", lambda doc: doc.models)
    return _Doc([_Model("Top"), _Model("Side"), _Model("Back"), _Model("Shelf", visible=False)])


@pytest.mark.parametrize("args, shot", [
    ({"show_only": ["side"]}, {"Side"}),
    ({"show_only": ["Shelf"]}, {"Shelf"}),
    ({"hide_bodies": ["Top", "Back", "Shelf"]}, {"Side"}),
    ({"show_only": ["Side"], "hide_sketches": True}, {"Side"}),
])
def test_shot_redraws_once_and_once_to_put_everything_back(part, args, shot):
    out = d.capture_view(part, view="current", fit=False, **args)
    assert _shot(part) == shot and _seen(part) == {"Top", "Side", "Back"}
    assert part.Application.redraws == 2 and part.Application.ScreenUpdating is True
    assert [p.Visible for p in part.profiles] == [True, False, True] and out["bodies_restored"] is True


def test_plain_shot_never_pauses_the_screen(part):
    d.capture_view(part, view="current", fit=False)
    assert part.Application.redraws == 0


def test_show_only_without_a_known_body_is_refused_and_touches_nothing(part):
    with pytest.raises(ValueError, match="Top, Side, Back, Shelf"):
        d.capture_view(part, view="current", fit=False, show_only=["Nope"])
    assert _seen(part) == {"Top", "Side", "Back"} and part.Application.ScreenUpdating is True


@pytest.mark.parametrize("args, seen", [
    ({"bodies": ["Side"], "only": True}, {"Side"}),
    ({"bodies": ["Side"], "visible": False, "only": True}, {"Top", "Back", "Shelf"}),
    ({"bodies": ["Top", "Back"], "visible": False}, {"Side"}),
    ({}, {"Top", "Side", "Back", "Shelf"}),
])
def test_show_bodies_redraws_once(part, args, seen):
    out = design.set_bodies_visible(part, **args)
    assert _seen(part) == seen == set(out["visible"])
    assert set(out["hidden"]) == {"Top", "Side", "Back", "Shelf"} - seen
    assert part.Application.redraws == 1 and part.Application.ScreenUpdating is True


def test_show_sketches_redraws_once(part):
    out = design.set_sketches_visible(part, False)
    assert out["changed"] == 2 and part.Application.redraws == 1 and part.Application.ScreenUpdating is True


def test_show_bodies_only_never_empties_the_screen_for_an_unknown_name(part):
    with pytest.raises(ValueError, match="Top, Side, Back, Shelf"):
        design.set_bodies_visible(part, ["Nope"], only=True)
    assert _seen(part) == {"Top", "Side", "Back"}


def test_show_bodies_names_a_body_that_cannot_be_switched(part):
    class Stuck(_Body):
        @property
        def Visible(self):   # noqa: N802
            return True

        @Visible.setter
        def Visible(self, value):   # noqa: N802
            raise RuntimeError("locked")
    part.models[0].Body = Stuck()
    out = design.set_bodies_visible(part, ["Top", "Side"], visible=False)
    assert out["refused"] == ["Top: locked"] and _seen(part) == {"Top", "Back"}
    assert "Top" in out["visible"] and "Side" in out["hidden"]


# ---- the screen must ALWAYS come back on: a paused Solid Edge looks frozen --------------------------------------
def test_screen_comes_back_on_after_an_error():
    app = _App()
    with pytest.raises(ZeroDivisionError), safety.screen_paused(app):
        assert app.ScreenUpdating is False
        1 / 0
    assert app.ScreenUpdating is True


def test_screen_comes_back_on_when_solid_edge_is_busy_at_first(monkeypatch):
    monkeypatch.setattr(safety.time, "sleep", lambda s: None)
    app = _App()
    app.refuse_on = 2
    with safety.screen_paused(app):
        pass
    assert app.ScreenUpdating is True


def test_a_screen_left_off_earlier_is_turned_on_too():
    app = _App()
    app._on = False
    with safety.screen_paused(app):
        pass
    assert app.ScreenUpdating is True


def test_work_goes_on_when_the_screen_cannot_be_paused():
    class NoPause:
        @property
        def ScreenUpdating(self):   # noqa: N802
            return True

        @ScreenUpdating.setter
        def ScreenUpdating(self, value):   # noqa: N802
            if not value:
                raise RuntimeError("not available")
    ran = []
    with safety.screen_paused(NoPause()):
        ran.append(1)
    assert ran == [1]
