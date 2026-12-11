"""add_annotation / add_center_lines argument rules (no Solid Edge)."""
import pytest

from solid_edge_mcp.se import draft_annot as A


def test_text_needs_place():
    with pytest.raises(ValueError, match="place_mm"):
        A.check_annotation_args("text", "NOTE", None, None, None)
    A.check_annotation_args("text", "NOTE", [100, 50], None, None)


@pytest.mark.parametrize("kind", ["callout", "balloon", "leader"])
def test_pointing_kinds_need_view_and_edge(kind):
    with pytest.raises(ValueError, match="view.*edge"):
        A.check_annotation_args(kind, "1", [100, 50], "front", None)
    with pytest.raises(ValueError, match="view.*edge"):
        A.check_annotation_args(kind, "1", [100, 50], None, {"body": "A", "side": "top"})


def test_unknown_kind_and_empty_text():
    with pytest.raises(ValueError, match="text.*callout.*balloon.*leader"):
        A.check_annotation_args("note", "x", [1, 1], None, None)
    with pytest.raises(ValueError, match="text"):
        A.check_annotation_args("text", "  ", [1, 1], None, None)


def test_multiline_text():
    assert A.norm_text("a\nb") == "a\r\nb"
    assert A.norm_text("a\r\nb") == "a\r\nb"


def test_center_lines_exactly_one_mode():
    with pytest.raises(ValueError, match="exactly one"):
        A.check_center_args(None, None, None)
    with pytest.raises(ValueError, match="exactly one"):
        A.check_center_args([{"at": [0, 0]}, {"at": [1, 0]}], "circles", None)
    with pytest.raises(ValueError, match="2 edges"):
        A.check_center_args([{"at": [0, 0]}], None, None)
    with pytest.raises(ValueError, match="circles"):
        A.check_center_args(None, "holes", None)
    A.check_center_args(None, None, [10, 20])


# ---- edit_callout_text: change the wording of an existing callout / balloon in place (2026-12-11) ----
import pytest  # noqa: E402

from solid_edge_mcp.se import draft_annot as _da  # noqa: E402


class _Balloon:
    def __init__(self, t):
        self.BalloonText = t

    @property
    def BalloonDisplayedText(self):  # noqa: N802
        return self.BalloonText


def test_edit_callout_text_sets_it_in_place(monkeypatch):
    b = _Balloon("ENTER SIZE")
    monkeypatch.setattr(_da, "items_sheet", lambda doc, sheet: "SHEET")
    monkeypatch.setattr(_da, "find_item", lambda sh, item, fp=None: b)
    r = _da.edit_callout_text(None, object(), "callout:11669", '36" W x 22" D', sheet="STONE")
    assert b.BalloonText == '36" W x 22" D'
    assert r["before"] == "ENTER SIZE" and r["text"] == '36" W x 22" D' and r["item"] == "callout:11669"


def test_edit_callout_text_refuses_other_kinds():
    with pytest.raises(ValueError, match="callout"):
        _da.edit_callout_text(None, object(), "text:21752", "X")


def test_edit_callout_text_keeps_property_links(monkeypatch):
    b = _Balloon("%{Document Number}-B")
    monkeypatch.setattr(_da, "items_sheet", lambda doc, sheet: "SHEET")
    monkeypatch.setattr(_da, "find_item", lambda sh, item, fp=None: b)
    with pytest.raises(ValueError, match="Document Number"):
        _da.edit_callout_text(None, object(), "callout:1", "TEST-A")
    assert b.BalloonText == "%{Document Number}-B"
    _da.edit_callout_text(None, object(), "callout:1", "%{Document Number}-A")      # keeps the link: fine
    _da.edit_callout_text(None, object(), "callout:1", "TEST-A", replace_links=True)
    assert b.BalloonText == "TEST-A"
