"""capture_view display mode + temporary body hiding (fake COM objects, no Solid Edge)."""
import pytest

from solid_edge_mcp.se import document as d


class _Body:
    def __init__(self, visible=True):
        self.Visible = visible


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
        self.log.append(("shot", self.RenderModeType, {m.BodyName: m.Body.Visible for m in self.models}))
        open(path, "wb").close()


class _Windows:
    Count = 1

    def __init__(self, view):
        self._w = type("W", (), {"View": view})()

    def Item(self, i):
        return self._w


class _Doc:
    Type = 1
    Name = "Fake.par"

    def __init__(self, models):
        self.log = []
        self.models = models
        self.Windows = _Windows(_View(self.log, models))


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
