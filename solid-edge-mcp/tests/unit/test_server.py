"""Tool registry checks (no Solid Edge needed: importing the server doesn't attach to Solid Edge)."""
import asyncio
import os
import re
import subprocess
import sys

import pytest

from solid_edge_mcp import server

READ_TOOLS = {"get_session_info", "get_active_document", "list_variables", "get_variable", "get_file_properties",
              "get_mass_properties", "list_features", "list_occurrences", "get_draft_info", "list_templates",
              "capture_view", "capture_drawing", "list_hole_settings", "check_design", "measure_bodies", "list_bodies",
              "list_surfaces", "get_selection", "check_changes", "list_materials", "measure", "get_attributes",
              "read_pdf", "trace_outline", "read_shape", "compare_shapes"}
NEVER_A_TOOL = {"run_python", "run_com", "recompute", "check_in", "check_out", "run_macro", "start_command"}


def _tools():
    return {t.name: t for t in asyncio.run(server.mcp.list_tools())}


def test_tool_count():
    assert len(_tools()) == 133
    assert {"trace_outline", "read_pdf"} <= set(_tools())
    assert "edit_callout_text" in _tools()
    assert "open_from_teamcenter" in _tools()
    assert {"new_drawing", "add_drawing_views", "set_view_bodies", "add_section_view", "add_detail_view", "add_component_views"} <= set(_tools())


def test_every_tool_documented():
    missing = [n for n, t in _tools().items() if not (t.description or "").strip()]
    assert not missing


def test_read_tools_are_marked_read_only_and_writes_are_not():
    tools = _tools()
    for name, t in tools.items():
        assert t.annotations.read_only_hint is (name in READ_TOOLS), name


def test_no_generic_or_banned_tools():
    assert not NEVER_A_TOOL & set(_tools())


# The server is generic (user rule 2026-11-30): domain knowledge belongs in the client's skills, not in what the
# server tells the model. Keep this list in sync with the domains the skills cover.
DOMAIN_WORDS = re.compile(
    r"(?i)\b(cushion|sofa|seat|drawer|reveal|slat|legs?|wood|upholster\w*|chair|cabinet|casegoods?|nightstand|"
    r"credenza|furniture|end frame|track arm|pillow|stretcher|shel(f|ves)|grommet|hospitality|kh_\w+|mini-fix)\b")


def test_instructions_and_tool_descriptions_are_generic():
    texts = {"INSTRUCTIONS": server.mcp.instructions or ""}
    texts.update({f"tool {n}": (t.description or "") + " " + str(t.input_schema) for n, t in _tools().items()})
    hits = {k: sorted({m.group(0).lower() for m in DOMAIN_WORDS.finditer(v)}) for k, v in texts.items()}
    assert not {k: v for k, v in hits.items() if v}


def test_timing_in_results_and_logs(tmp_path, monkeypatch):
    """Reads and writes report elapsed_s; calls.log gets every call, actions.log gets duration_ms (plan step 3)."""
    import json
    from solid_edge_mcp import app
    from solid_edge_mcp.core import environment, safety

    class FakeWorker:
        async def run(self, fn, retry_busy=True):
            return fn(None)

    monkeypatch.setattr(app, "worker", FakeWorker())
    monkeypatch.setattr(app, "CALLS_LOG", tmp_path / "calls.log")
    monkeypatch.setattr(safety, "ACTION_LOG", tmp_path / "actions.log")
    monkeypatch.setattr(environment, "current", lambda _app: "offline")

    r = asyncio.run(app._run(lambda _app: {"x": 1}, "list_bodies"))
    w = asyncio.run(app._write(lambda _app: {"document": "d.par"}, "add_body", {"name": "A"}))
    assert isinstance(r["elapsed_s"], float) and isinstance(w["elapsed_s"], float)
    calls = [json.loads(s) for s in (tmp_path / "calls.log").read_text().splitlines()]
    assert [(c["tool"], c["kind"], c["ok"]) for c in calls] == [("list_bodies", "read", True),
                                                                ("add_body", "write", True)]
    action = json.loads((tmp_path / "actions.log").read_text().splitlines()[-1])
    assert action["tool"] == "add_body" and isinstance(action["duration_ms"], int)


def test_failed_calls_go_to_problem_log(tmp_path, monkeypatch):
    """Every failed / refused tool call lands in problems.log by itself (user 2026-12-11)."""
    from solid_edge_mcp import app
    from solid_edge_mcp.core import reports, safety
    from mcp.server.mcpserver.exceptions import ToolError

    class FakeWorker:
        async def run(self, fn, retry_busy=True):
            return fn(None)

    def boom(_app):
        raise RuntimeError("no such body")

    def refuse(_app):
        raise safety.WriteRefused("saved part")

    monkeypatch.setattr(app, "worker", FakeWorker())
    monkeypatch.setattr(app, "CALLS_LOG", tmp_path / "calls.log")
    monkeypatch.setattr(safety, "ACTION_LOG", tmp_path / "actions.log")
    monkeypatch.setattr(reports, "LOG_DIR", tmp_path)
    for call in (lambda: app._run(boom, "list_bodies"),
                 lambda: app._write(refuse, "extrude", {"document": "Part1", "distance": 5})):
        with pytest.raises(ToolError):
            asyncio.run(call())
    text = (tmp_path / "problems.log").read_text(encoding="utf-8")
    assert "FAILED  list_bodies" in text and "RuntimeError: no such body" in text
    assert "REFUSED  extrude" in text and "document: Part1" in text and '"distance": 5' in text


def test_data_folder_env_override(tmp_path):
    code = "from solid_edge_mcp.core import paths, safety; print(paths.DATA_DIR); print(safety.ACTION_LOG)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={**os.environ, "SE_MCP_DATA": str(tmp_path)}).stdout.splitlines()
    assert out[0] == str(tmp_path)
    assert out[1] == str(tmp_path / "logs" / "actions.log")
