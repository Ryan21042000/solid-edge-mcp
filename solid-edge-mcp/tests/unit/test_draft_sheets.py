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


# ---- set_table_cells redraws the table (2026-12-11: values were stored but the sheet showed the old ones) ----
from solid_edge_mcp.se import draft_sheets as _ds  # noqa: E402


class _Cell:
    def __init__(self):
        self.value = ""


class _Count:
    def __init__(self, n):
        self.Count = n


class _Table:
    Name = "Table 1"

    def __init__(self):
        self.Rows, self.Columns = _Count(2), _Count(2)
        self.cells = {(r, c): _Cell() for r in (1, 2) for c in (1, 2)}
        self.updates = 0

    def Cell(self, r, c):  # noqa: N802
        return self.cells[(r, c)]

    def Update(self):  # noqa: N802
        self.updates += 1


class _Tables:
    def __init__(self, t):
        self.t, self.Count = t, 1

    def Item(self, i):  # noqa: N802
        return self.t


class _Doc:
    def __init__(self, t):
        self.Tables = _Tables(t)


class _App:
    DisplayAlerts = True


def test_set_table_cells_updates_the_table_once():
    t = _Table()
    r = _ds.set_table_cells(_App(), _Doc(t), 1, [{"row": 1, "col": 2, "value": "X"}, {"row": 2, "col": 1, "value": "Y"}])
    assert t.cells[(1, 2)].value == "X" and r["written"][1]["value"] == "Y"
    assert t.updates == 1


def test_set_table_cells_line_breaks_become_crlf():
    # Solid Edge drops a bare "\n" ("AB" on one line); "\r\n" = a line break inside the cell (live 2026-12-11)
    t = _Table()
    _ds.set_table_cells(_App(), _Doc(t), 1, [{"row": 1, "col": 1, "value": "A\nB\r\nC"}])
    assert t.cells[(1, 1)].value == "A\r\nB\r\nC"
