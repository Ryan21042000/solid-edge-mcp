"""draft_items: item ids, fingerprints, cleanup on failure, include words (no Solid Edge)."""
import pytest

from solid_edge_mcp.se import draft_items as I


def test_parse_id():
    assert I.parse_id("dimension:3") == ("dimension", 3)
    assert I.parse_id(" Text:20640 ") == ("text", 20640)


@pytest.mark.parametrize("bad", ["dimension", "dimension:x", "view:3", ":3", "dimension:0", ""])
def test_parse_id_refuses_bad_ids(bad):
    with pytest.raises(ValueError, match="get_draft_info"):
        I.parse_id(bad)


def test_fingerprint_same_box_same_kind_equal_moved_differs():
    box = (10.0, 20.0, 30.0, 40.0)
    assert I.fingerprint("dimension", box) == I.fingerprint("dimension", tuple(box))
    assert I.fingerprint("dimension", box) != I.fingerprint("dimension", (11.0, 20.0, 31.0, 40.0))
    assert I.fingerprint("dimension", box) != I.fingerprint("text", box)


class _Fake:
    def __init__(self, name, log):
        self.name, self.log = name, log

    def Delete(self):
        self.log.append(self.name)


def test_created_deletes_newest_first_and_reraises():
    log = []
    with pytest.raises(RuntimeError, match="boom"):
        with I.created() as made:
            made.append(_Fake("a", log))
            made.append(_Fake("b", log))
            raise RuntimeError("boom")
    assert log == ["b", "a"]


def test_created_keeps_items_on_success():
    log = []
    with I.created() as made:
        made.append(_Fake("a", log))
    assert log == []


def test_created_survives_a_failing_delete():
    log = []

    class Broken:
        def Delete(self):
            raise OSError("gone")

    with pytest.raises(RuntimeError):
        with I.created() as made:
            made.append(_Fake("a", log))
            made.append(Broken())
            raise RuntimeError("boom")
    assert log == ["a"]


def test_check_include():
    assert I.check_include(None) == []
    assert I.check_include(["Dimensions", "edges"]) == ["dimensions", "edges"]
    with pytest.raises(ValueError, match="annotations.*blocks"):
        I.check_include(["dimensions", "views"])


def test_item_key_from_key_or_name():
    class K:
        Key = "20640"
        Name = "Dimension 20640"

    class N:
        Name = "Text Box 77"

    assert I.item_key(K(), 1) == 20640
    assert I.item_key(N(), 1) == 77
    assert I.item_key(object(), 5) == 5


def test_draft_info_checks_include_before_reading():
    from solid_edge_mcp.se import draft
    with pytest.raises(ValueError, match="allowed"):
        draft.draft_info(object(), include=["views"])


def test_get_draft_info_tool_takes_include_and_units():
    import inspect
    from solid_edge_mcp.tools import info
    params = inspect.signature(info.get_draft_info).parameters
    assert "include" in params and "units" in params
