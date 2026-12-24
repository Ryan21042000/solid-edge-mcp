"""capture_view display mode, bodies shown / hidden for one shot, show_bodies (fake COM objects, no Solid Edge)."""
import pytest

from solid_edge_mcp.se import design
from solid_edge_mcp.se import document as d
from solid_edge_mcp.se import part as se_part
from solid_edge_mcp.se import visibility


class _Body:
    """Counts how often its own Visible is switched: in Solid Edge every switch is one redraw."""

    def __init__(self, visible=True):
        self._visible, self.switches = visible, 0

    @property
    def Visible(self):   # noqa: N802
        return self._visible

    @Visible.setter
    def Visible(self, value):   # noqa: N802
        self._visible = value
        self.switches += 1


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
    Name = "Fake.par"

    def __init__(self, models):
        self.log = []
        self.models = models
        self.Windows = _Windows(_View(self.log, models))
        self.Windows.Item(1).View.doc = self
        self.profiles = [_Body(True), _Body(False), _Body(True)]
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


# ---- bodies shown / hidden in ONE step (Show Only / Show / Hide), not one redraw per body ----------------------
class _Part(_Doc):
    """A part with Solid Edge's three commands. mode: "works", "no effect" (returns, nothing changes) or "refused"."""

    FullName = "Fake.par"

    def __init__(self, models, mode="works"):
        super().__init__(models)
        self.mode = mode

    def _command(self, name, count, objects, visible_after):
        assert count == len(objects) > 0, "an empty list could mean: whatever the user has selected"
        self.log.append((name, [m.BodyName for m in objects]))
        if self.mode == "refused":
            raise RuntimeError("E_FAIL")
        if self.mode == "works":
            for m in self.models:
                m.Body._visible = visible_after(m, m.Body._visible)

    def ShowOnly(self, n, objects):   # noqa: N802
        self._command("ShowOnly", n, objects, lambda m, was: m in objects)

    def Show(self, n, objects):   # noqa: N802
        self._command("Show", n, objects, lambda m, was: was or m in objects)

    def Hide(self, n, objects):   # noqa: N802
        self._command("Hide", n, objects, lambda m, was: was and m not in objects)

    def commands(self):
        return [e for e in self.log if e[0] in ("ShowOnly", "Show", "Hide", "shot") and e != "camera"]

    def seen(self):
        return {m.BodyName for m in self.models if m.Body.Visible}

    def switches(self):
        return sum(m.Body.switches for m in self.models)


@pytest.fixture
def make_part(monkeypatch, tmp_path):
    monkeypatch.setattr(d, "DEFAULT_SCRATCH", tmp_path)
    for module in (d, se_part):
        monkeypatch.setattr(module, "_design_models", lambda doc: doc.models)
    monkeypatch.setattr(visibility, "_objects", list)   # the COM array of the bodies
    return lambda mode="works": _Part([_Model("Top"), _Model("Side"), _Model("Back"),
                                       _Model("Shelf", visible=False)], mode)


def _shot(part):
    return {name for name, on in next(e for e in part.log if e[0] == "shot")[2].items() if on}


def test_show_only_shot_takes_one_command_and_one_to_restore(make_part):
    part = make_part()
    d.capture_view(part, view="current", fit=False, show_only=["side"])
    steps = [e if e[0] != "shot" else "shot" for e in part.commands()]
    assert steps == [("ShowOnly", ["Side"]), "shot", ("Show", ["Top", "Back"])]
    assert _shot(part) == {"Side"} and part.seen() == {"Top", "Side", "Back"}
    assert part.switches() == 0


def test_show_only_of_a_hidden_body_leaves_it_hidden_again(make_part):
    part = make_part()
    out = d.capture_view(part, view="current", fit=False, show_only=["Shelf"])
    assert _shot(part) == {"Shelf"} and part.seen() == {"Top", "Side", "Back"}
    assert part.switches() == 0 and out["bodies_restored"] is True


def test_hide_bodies_shot_takes_one_command_and_one_to_restore(make_part):
    part = make_part()
    d.capture_view(part, view="current", fit=False, hide_bodies=["Top", "Back", "Shelf"])
    steps = [e if e[0] != "shot" else "shot" for e in part.commands()]
    assert steps == [("Hide", ["Top", "Back"]), "shot", ("Show", ["Top", "Back"])]
    assert _shot(part) == {"Side"} and part.seen() == {"Top", "Side", "Back"}
    assert part.switches() == 0


@pytest.mark.parametrize("mode", ["refused", "no effect"])
def test_shot_and_restore_still_right_when_the_command_does_not_work(make_part, mode):
    part = make_part(mode)
    out = d.capture_view(part, view="current", fit=False, show_only=["Shelf"])
    assert _shot(part) == {"Shelf"} and part.seen() == {"Top", "Side", "Back"}
    assert out["bodies_restored"] is True


def test_show_only_without_a_known_body_is_refused_and_touches_nothing(make_part):
    part = make_part()
    with pytest.raises(ValueError, match="Top, Side, Back, Shelf"):
        d.capture_view(part, view="current", fit=False, show_only=["Nope"])
    assert part.commands() == [] and part.seen() == {"Top", "Side", "Back"}


@pytest.mark.parametrize("args, command, seen", [
    ({"bodies": ["Side"], "only": True}, ("ShowOnly", ["Side"]), {"Side"}),
    ({"bodies": ["Side"], "visible": False, "only": True}, ("ShowOnly", ["Top", "Back", "Shelf"]), {"Top", "Back", "Shelf"}),
    ({"bodies": ["Top", "Back"], "visible": False}, ("Hide", ["Top", "Back"]), {"Side"}),
    ({}, ("Show", ["Shelf"]), {"Top", "Side", "Back", "Shelf"}),
])
def test_show_bodies_takes_one_command(make_part, args, command, seen):
    part = make_part()
    out = design.set_bodies_visible(part, **args)
    assert part.commands() == [command] and part.switches() == 0
    assert part.seen() == seen == set(out["visible"])
    assert set(out["hidden"]) == {"Top", "Side", "Back", "Shelf"} - seen


def test_show_bodies_does_nothing_when_all_is_as_asked(make_part):
    part = make_part()
    design.set_bodies_visible(part, ["Top"], visible=True)
    assert part.commands() == [] and part.switches() == 0


def test_show_bodies_only_never_empties_the_screen_for_an_unknown_name(make_part):
    part = make_part()
    with pytest.raises(ValueError, match="Top, Side, Back, Shelf"):
        design.set_bodies_visible(part, ["Nope"], only=True)
    assert part.seen() == {"Top", "Side", "Back"}


def test_show_bodies_names_a_body_that_cannot_be_switched(make_part, monkeypatch):
    part = make_part("refused")

    class Stuck(_Body):
        @property
        def Visible(self):   # noqa: N802
            return True

        @Visible.setter
        def Visible(self, value):   # noqa: N802
            raise RuntimeError("locked")
    part.models[0].Body = Stuck()
    out = design.set_bodies_visible(part, ["Top", "Side"], visible=False)
    assert out["refused"] == ["Top: locked"] and part.seen() == {"Top", "Back"}
    assert "Top" in out["visible"] and "Side" in out["hidden"]
