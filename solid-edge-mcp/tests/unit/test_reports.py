"""report_issue file writer (no Solid Edge)."""
import pytest

from solid_edge_mcp import __version__
from solid_edge_mcp.core import reports


def test_report_file(tmp_path, monkeypatch):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "calls.log").write_text("\n".join(f"line {i}" for i in range(100)), encoding="utf-8")
    monkeypatch.setattr(reports, "LOG_DIR", logs)
    out = reports.write_report("delete_body leaves the body", "did X, got Y", tool="delete_body",
                               document="Part1", args={"body": "A"}, error="0x80004003 E_POINTER",
                               session={"version": "226.0", "environment": "online"}, folder=tmp_path / "r")
    text = open(out["report"], encoding="utf-8").read()
    assert text.startswith("# delete_body leaves the body")
    assert f"solid-edge-mcp {__version__}" in text and "226.0 (online)" in text
    assert "0x80004003" in text and '"body": "A"' in text and "did X, got Y" in text
    assert "line 99" in text and "line 59" not in text          # last 40 lines only
    assert "actions.log" not in text                            # missing logs skipped
    again = reports.write_report("delete_body leaves the body", folder=tmp_path / "r")
    assert again["report"] != out["report"]                     # same second, no overwrite


def test_empty_summary_refused(tmp_path):
    with pytest.raises(ValueError):
        reports.write_report("  ", folder=tmp_path)
