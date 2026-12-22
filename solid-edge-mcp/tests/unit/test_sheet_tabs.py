"""refresh_tabs: the tab strip is rebuilt and the user's background-tab setting put back (G80)."""
import pytest

from solid_edge_mcp.se import draft_sheets


class _Win:
    def __init__(self, shown):
        self.log = []
        self.__dict__["_v"] = shown

    @property
    def DisplayBackgroundSheetTabs(self):
        return self._v

    @DisplayBackgroundSheetTabs.setter
    def DisplayBackgroundSheetTabs(self, v):
        self.log.append(v)
        self.__dict__["_v"] = v


@pytest.mark.parametrize("shown", [False, True])
def test_refresh_tabs_toggles_and_restores(monkeypatch, shown):
    win = _Win(shown)
    monkeypatch.setattr(draft_sheets, "items", lambda c: iter(c))
    draft_sheets.refresh_tabs(type("Doc", (), {"Windows": [win]})())
    assert win.log == [not shown, shown]
    assert win.DisplayBackgroundSheetTabs is shown
