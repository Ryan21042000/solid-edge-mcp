"""open_from_teamcenter helpers and orchestrator (no Solid Edge, no Teamcenter)."""
import pytest

from solid_edge_mcp.se import tc_open


def _exists(revs):
    calls = []

    def f(r):
        calls.append(r)
        return r in revs
    return f, calls


def test_latest_numeric_stops_after_two_misses():
    f, calls = _exists({"1", "2"})
    assert tc_open.latest_revision(f) == ("2", ["1", "2"])
    assert calls[:4] == ["1", "2", "3", "4"] and "5" not in calls


def test_latest_letters_and_numeric_wins():
    assert tc_open.latest_revision(_exists({"A", "B"})[0])[0] == "B"
    assert tc_open.latest_revision(_exists({"1", "A"})[0])[0] == "1"


def test_latest_none_found():
    with pytest.raises(ValueError, match="not found in Teamcenter"):
        tc_open.latest_revision(_exists(set())[0])


NAMES = ["x_dft.pdf", "x.par", "x.jt", "x.dft"]


def test_choose_file_defaults():
    assert tc_open.choose_file(NAMES, None) == "x.par"
    assert tc_open.choose_file(["x.dft", "x_dft.pdf"], None) == "x.dft"
    assert tc_open.choose_file(["x.asm", "x.dft"], None) == "x.asm"


def test_choose_file_ambiguous_lists_candidates():
    with pytest.raises(ValueError, match=r"a\.par.*b\.par"):
        tc_open.choose_file(["a.par", "b.par"], None)


def test_choose_file_given_and_missing():
    assert tc_open.choose_file(NAMES, "x.dft") == "x.dft"
    with pytest.raises(ValueError, match="x.par, x.jt, x.dft|not in this revision"):
        tc_open.choose_file(NAMES, "y.par")


def test_choose_file_case_and_spaces():
    assert tc_open.choose_file(NAMES, " X.PAR ") == "x.par"


def test_no_solid_edge_document():
    with pytest.raises(ValueError, match="no Solid Edge document"):
        tc_open.choose_file(["x.jt", "x_dft.pdf"], None)


def test_download_plan():
    assert tc_open.download_plan("x.par") == (False, 2, [89])
    assert tc_open.download_plan("x.psm") == (False, 2, [89])
    assert tc_open.download_plan("x.dft") == (False, 1, [90, 95])
    assert tc_open.download_plan("x.asm") == (True, 0, [89, 95])
