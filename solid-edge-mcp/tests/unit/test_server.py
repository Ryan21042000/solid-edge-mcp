"""Tool registry checks (no Solid Edge needed: importing the server doesn't attach to Solid Edge)."""
import asyncio
import os
import subprocess
import sys

from solid_edge_mcp import server

READ_TOOLS = {"get_session_info", "get_active_document", "list_variables", "get_variable", "get_file_properties",
              "get_mass_properties", "list_features", "list_occurrences", "get_draft_info", "list_templates",
              "capture_view", "list_hole_settings", "check_design", "measure_bodies", "list_bodies"}
NEVER_A_TOOL = {"run_python", "run_com", "recompute", "check_in", "check_out", "run_macro", "start_command"}


def _tools():
    return {t.name: t for t in asyncio.run(server.mcp.list_tools())}


def test_tool_count():
    assert len(_tools()) == 52


def test_every_tool_documented():
    missing = [n for n, t in _tools().items() if not (t.description or "").strip()]
    assert not missing


def test_read_tools_are_marked_read_only_and_writes_are_not():
    tools = _tools()
    for name, t in tools.items():
        assert t.annotations.read_only_hint is (name in READ_TOOLS), name


def test_no_generic_or_banned_tools():
    assert not NEVER_A_TOOL & set(_tools())


def test_data_folder_env_override(tmp_path):
    code = "from solid_edge_mcp.core import paths, safety; print(paths.DATA_DIR); print(safety.ACTION_LOG)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={**os.environ, "SE_MCP_DATA": str(tmp_path)}).stdout.splitlines()
    assert out[0] == str(tmp_path)
    assert out[1] == str(tmp_path / "logs" / "actions.log")
