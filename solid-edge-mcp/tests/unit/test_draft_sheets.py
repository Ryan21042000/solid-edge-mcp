"""edit_sheets / set_table_cells / set_drawing_properties rules (no Solid Edge)."""
import pytest

from solid_edge_mcp.se import draft_sheets as S


def test_unknown_action():
    with pytest.raises(ValueError, match="add.*rename.*delete.*activate.*move"):
        S.check_sheet_args("copy", "Sheet1", None, None)


@pytest.mark.parametrize("action,new_name,number,msg", [
    ("rename", None, None, "new_name"), ("move", None, None, "number"), ("add", None, None, None)])
def test_sheet_args(action, new_name, number, msg):
    if msg:
        with pytest.raises(ValueError, match=msg):
            S.check_sheet_args(action, "Sheet1", new_name, number)
    else:
        S.check_sheet_args(action, "Sheet9", new_name, number)


def test_delete_with_views_needs_confirm():
    with pytest.raises(ValueError, match="confirm"):
        S.delete_guard("Sheet2", 3, False)
    S.delete_guard("Sheet2", 3, True)
    S.delete_guard("Sheet2", 0, False)


def test_cells_outside_table():
    with pytest.raises(ValueError, match="6 rows x 2 columns"):
        S.check_cells([{"row": 7, "col": 1, "value": "x"}], 6, 2, 0)
    S.check_cells([{"row": 7, "col": 1, "value": "x"}], 6, 2, 1)     # a row added first
    with pytest.raises(ValueError, match="row.*col.*value"):
        S.check_cells([{"row": 1, "value": "x"}], 6, 2, 0)


def test_unknown_properties_listed():
    have = {"Title": "SummaryInformation", "Project": "ProjectInformation", "Finish": "Custom"}
    assert S.match_properties({"title": "A", "Finish": "B"}, have) == {"Title": "A", "Finish": "B"}
    with pytest.raises(ValueError, match="Colour.*Finish.*Project.*Title"):
        S.match_properties({"Colour": "red"}, have)
