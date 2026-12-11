"""Problem log: automatic entries for failed calls + Claude's report_issue entries (no Solid Edge)."""
import pytest

from solid_edge_mcp import __version__
from solid_edge_mcp.core import reports


def test_failed_call_logged(tmp_path):
    reports.log_problem("FAILED", "delete_body", {"hresult": "0x80004003", "message": "E_POINTER"},
                        args={"body": "A"}, document="Part1", log_dir=tmp_path)
    reports.log_problem("REFUSED", "extrude", "saved part", log_dir=tmp_path)
    text = (tmp_path / "problems.log").read_text(encoding="utf-8")
    assert text.count("--- session:") == 1 and f"server {__version__}" in text   # one session line per process
    assert "FAILED  delete_body" in text and "document: Part1" in text
    assert '"body": "A"' in text and "0x80004003" in text
    assert "REFUSED  extrude" in text and "error: saved part" in text


def test_report_appends_to_same_log(tmp_path):
    out = reports.write_report("delete_body leaves the body", "did X, got Y", tool="delete_body",
                               document="Part1", args={"body": "A"}, error="0x80004003 E_POINTER",
                               session={"version": "226.0", "environment": "online"}, log_dir=tmp_path)
    assert out["logged"].endswith("problems.log")
    reports.write_report("second", log_dir=tmp_path)
    text = (tmp_path / "problems.log").read_text(encoding="utf-8")
    assert "REPORTED  delete_body leaves the body" in text and "226.0 (online)" in text
    assert "what happened: did X, got Y" in text and "REPORTED  second" in text


def test_long_values_cut_and_rotation(tmp_path, monkeypatch):
    reports.log_problem("FAILED", "t", "x" * 10000, log_dir=tmp_path)
    assert "...(cut)" in (tmp_path / "problems.log").read_text(encoding="utf-8")
    monkeypatch.setattr(reports, "MAX_BYTES", 10)
    reports.log_problem("FAILED", "t2", "y", log_dir=tmp_path)
    assert (tmp_path / "problems.1.log").exists()
    assert "t2" in (tmp_path / "problems.log").read_text(encoding="utf-8")


def test_empty_summary_refused(tmp_path):
    with pytest.raises(ValueError):
        reports.write_report("  ", log_dir=tmp_path)


def test_log_problem_never_raises(tmp_path):
    bad = tmp_path / "file_not_dir"
    bad.write_text("x")
    reports.log_problem("FAILED", "t", "e", log_dir=bad)   # can't create the folder: silently skipped
