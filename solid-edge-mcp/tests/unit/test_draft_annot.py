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
