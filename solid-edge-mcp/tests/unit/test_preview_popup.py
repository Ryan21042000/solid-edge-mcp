"""Build sketch popup: an animated page (the steps drawn one by one) opened in its own Edge app window."""
import json
import re

from solid_edge_mcp.preview import popup
from solid_edge_mcp.preview.simulate import simulate
from test_preview_render import NIGHTSTAND
from test_preview_simulate import calls


def page_data(path):
    m = re.search(r"<script id=\"data\" type=\"application/json\">(.*?)</script>", path.read_text(encoding="utf-8"),
                  re.S)
    return json.loads(m.group(1))


def test_page_holds_every_step_frame(tmp_path):
    sim = simulate(calls(*NIGHTSTAND, units="in"))
    path = popup.write_page(sim, "in", "Nightstand", tmp_path)
    assert path.suffix == ".html" and path.parent == tmp_path
    d = page_data(path)
    assert d["title"] == "Nightstand" and d["units"] == "in"
    assert [f["n"] for f in d["frames"]] == [1, 2, 3, 4, 5, 6, 7]
    assert d["overall"] == [24, 20, 31]
    assert d["not_drawn"] == ["add_round"]


def test_page_text_cannot_break_out_of_the_script(tmp_path):
    sim = simulate(calls({"tool": "add_panels", "panels": [{"name": "</script><b>x", "x": 0, "y": 0, "z": 0,
                                                            "width": 1, "depth": 1, "height": 1}]}))
    text = popup.write_page(sim, "mm", "t", tmp_path).read_text(encoding="utf-8")
    assert "</script><b>" not in text
    assert "</script><b>x" in json.dumps(page_data(popup.write_page(sim, "mm", "t", tmp_path))["frames"])


class FakeProc:
    started = []

    def __init__(self, args, **kw):
        self.args, self.kw, self.killed = args, kw, False
        FakeProc.started.append(self)

    def poll(self):
        return 1 if self.killed else None

    def terminate(self):
        self.killed = True

    def wait(self, timeout=None):
        return 1


def test_show_opens_one_edge_app_window(monkeypatch, tmp_path):
    FakeProc.started = []
    monkeypatch.setattr(popup.subprocess, "Popen", FakeProc)
    monkeypatch.setattr(popup, "_proc", None)
    monkeypatch.setattr(popup, "_edge", lambda: r"C:\Edge\msedge.exe")
    page = tmp_path / "a b.html"
    page.write_text("x")
    assert popup.show(page) is True
    a = FakeProc.started[0].args
    assert a[0] == r"C:\Edge\msedge.exe"
    assert any(x.startswith("--app=file:///") and "a%20b.html" in x for x in a)
    assert any(x.startswith("--user-data-dir=") for x in a)
    popup.show(page)
    assert FakeProc.started[0].killed and not FakeProc.started[1].killed     # the new sketch replaces the old


def test_show_without_edge_uses_the_default_browser(monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(popup, "_proc", None)
    monkeypatch.setattr(popup, "_edge", lambda: None)
    monkeypatch.setattr(popup.os, "startfile", lambda p: opened.append(p), raising=False)
    assert popup.show(tmp_path / "a.html") is True and opened


def test_show_fails_quietly(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise OSError("blocked")
    monkeypatch.setattr(popup, "_proc", None)
    monkeypatch.setattr(popup, "_edge", lambda: r"C:\Edge\msedge.exe")
    monkeypatch.setattr(popup.subprocess, "Popen", boom)
    assert popup.show(tmp_path / "a.html") is False


def test_inside_the_chat_panel_the_panel_shows_it(monkeypatch, tmp_path):
    """The chat panel starts Claude with SE_MCP_PREVIEW_WINDOW=panel and opens its own preview window."""
    def no_window(*a, **k):
        raise AssertionError("opened Edge inside the panel")
    monkeypatch.setenv("SE_MCP_PREVIEW_WINDOW", "panel")
    monkeypatch.setattr(popup.subprocess, "Popen", no_window)
    monkeypatch.setattr(popup.os, "startfile", no_window, raising=False)
    monkeypatch.setattr(popup, "_proc", None)
    assert popup.show(tmp_path / "a.html") is True


def test_page_has_a_chat_box_for_the_panel(tmp_path):
    sim = simulate(calls(*NIGHTSTAND, units="in"))
    text = popup.write_page(sim, "in", "t", tmp_path).read_text(encoding="utf-8")
    assert 'id="ask"' in text and "chrome.webview" in text
