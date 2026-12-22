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


# ---- move / delete (Task 9) ----------------------------------------------------------------------------------
class _Obj:
    def __init__(self, key, log):
        self.Key, self.Name, self.log = str(key), f"Dimension {key}", log

    def Delete(self):
        self.log.append(int(self.Key))

    def Range(self):
        return (0.0, 0.0, 0.01, 0.01)


class _Coll:
    def __init__(self, objs):
        self._o = objs

    @property
    def Count(self):
        return len(self._o)

    def Item(self, i):
        return self._o[i - 1]


class _Sheet:
    def __init__(self, name, section, objs=()):
        self.Name, self.SectionType = name, section
        self.Dimensions = _Coll(list(objs))


class _Doc:
    def __init__(self, sheets):
        self.Sheets = _Coll(sheets)
        self.ActiveSheet = sheets[0]


def test_item_refs_accept_ids_and_dicts_and_refuse_duplicates():
    assert I.item_refs(["dimension:3", {"id": "text:5", "fingerprint": "ab"}]) == [
        ("dimension:3", None), ("text:5", "ab")]
    with pytest.raises(ValueError, match="twice"):
        I.item_refs(["dimension:3", "Dimension:3"])
    with pytest.raises(ValueError, match="items"):
        I.item_refs([])


def test_items_sheet_refuses_background():
    doc = _Doc([_Sheet("Sheet1", 0), _Sheet("Background A", 1)])
    with pytest.raises(ValueError, match="background"):
        I.items_sheet(doc, "Background A")
    assert I.items_sheet(doc, None).Name == "Sheet1"


def test_delete_newest_key_first_and_nothing_if_one_is_missing():
    log = []
    sh = _Sheet("Sheet1", 0, [_Obj(10, log), _Obj(30, log), _Obj(20, log)])
    doc = _Doc([sh])
    with pytest.raises(ValueError, match="dimension:99"):
        I.delete_items(None, doc, None, ["dimension:10", "dimension:99"])
    assert log == []
    out = I.delete_items(None, doc, None, ["dimension:10", "dimension:30", "dimension:20"])
    assert log == [30, 20, 10]
    assert out["deleted"] == ["dimension:30", "dimension:20", "dimension:10"]


def test_dimension_moves_across_its_line_only():
    assert I.dimension_move(False, 3.0, 5.0) == (5.0, "x")     # horizontal line: moves up / down
    assert I.dimension_move(True, 3.0, 0.0) == (3.0, None)     # vertical line: moves left / right
    assert I.dimension_move(False, 0.0, 5.0) == (5.0, None)


def test_delete_order_fills_first_then_highest_key():
    refs = ["line:5", "fill:2", "dimension:9", "text:7"]
    assert I.delete_order(refs) == ["fill:2", "dimension:9", "text:7", "line:5"]


# ---- tables report where they sit (2026-12-11: a template keeps a lookalike table beside the paper) ----
class _TpSetup:
    SheetWidth, SheetHeight = 0.4318, 0.2794


class _TpSheet:
    def __init__(self, name):
        self.Name, self.SheetSetup = name, _TpSetup()


class _TpColl:
    def __init__(self, xs):
        self.xs, self.Count = xs, len(xs)

    def Item(self, i):  # noqa: N802
        return self.xs[i - 1]


class _TpPage:
    def __init__(self, x, y):
        self.x, self.y, self.Sheet = x, y, "MAIN"

    def GetOrigin(self):  # noqa: N802
        return (self.x, self.y)


class _TpCol:
    HeaderRowValue = "H"


class _TpCell:
    value = "v"


class _TpTbl:
    def __init__(self, name, x, y):
        self.Name, self.Pages = name, _TpColl([_TpPage(x, y)])
        self.Rows, self.Columns = _TpColl([1]), _TpColl([_TpCol()])

    def Cell(self, r, c):  # noqa: N802
        return _TpCell()


class _TpTDoc:
    def __init__(self, tables):
        self.Tables, self.Sheets = _TpColl(tables), _TpColl([_TpSheet("MAIN")])


def test_tables_report_sheet_and_whether_on_the_paper():
    t = I.tables_info(_TpTDoc([_TpTbl("beside", -0.1128, 0.262), _TpTbl("inside", 0.0994, 0.2731)]))
    assert [x["on_sheet"] for x in t] == [False, True]
    assert t[0]["sheet"] == "MAIN" and t[1]["origin_mm"] == [99.4, 273.1]


def test_annotation_shows_linked_property_codes():
    class B:
        BalloonText, BalloonDisplayedText = "%{Document Number}-B", "--B"
    class C:
        BalloonText, BalloonDisplayedText = "ENTER SIZE", "ENTER SIZE"
    assert I._annotation(B()) == {"text": "--B", "source_text": "%{Document Number}-B"}
    assert I._annotation(C()) == {"text": "ENTER SIZE"}


def test_find_keeps_only_matching_items_and_rows():
    info = {"document": "D", "sheets": [{"name": "S1", "views": [{"name": "V", "orientation": "front", "scale": "1:2"}]}],
            "model_links": ["x"], "sheet_items": [
                {"sheet": "S1", "items": [{"id": "callout:1", "text": "HORIZONTAL\r\nGRAIN"}, {"id": "text:2", "text": None}],
                 "view_items": {"V": [{"id": "block:3", "name": "VENEER GRAIN"}], "W": [{"id": "block:4", "name": "OPEN"}]}},
                {"sheet": "S2", "items": [{"id": "text:5", "text": "nothing"}], "view_items": {}}],
            "tables": [{"index": 1, "header": ["MATERIAL", "KH"], "cells": [["VENEER", None], ["METAL", "BRONZE"]]},
                       {"index": 2, "header": ["METAL"], "cells": [["x"]]}]}
    out = I.filter_found(info, I.find_words(["horizontal  grain", "Metal"]))
    assert [s["sheet"] for s in out["sheet_items"]] == ["S1"]
    assert [i["id"] for i in out["sheet_items"][0]["items"]] == ["callout:1"] and out["sheet_items"][0]["view_items"] == {}
    assert out["tables"] == [{"index": 1, "header": ["MATERIAL", "KH"], "found_rows": [{"row": 2, "cells": ["METAL", "BRONZE"]}]}]
    assert out["found"] == 2 and "model_links" not in out
    assert out["sheets"] == [{"name": "S1", "views": [{"name": "V", "orientation": "front"}]}]
    none = I.filter_found(info, ["zzz"])
    assert none["found"] == 0 and none["tables"] == [] and "find_note" in none


def test_find_words():
    from solid_edge_mcp.se import draft
    assert I.find_words("  METAL ") == ["metal"] and I.find_words(["a", " "]) == ["a"] and I.find_words(None) == []
    with pytest.raises(ValueError, match="find"):
        draft.draft_info(object(), find=" ")
