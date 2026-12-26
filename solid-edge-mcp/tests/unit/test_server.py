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
              "read_pdf", "trace_outline", "measure_drawing", "read_shape", "compare_shapes", "section_outlines", "subd_points"}
NEVER_A_TOOL = {"run_python", "run_com", "recompute", "check_in", "check_out", "run_macro", "start_command"}


def _tools():
    return {t.name: t for t in asyncio.run(server.mcp.list_tools())}


def test_tool_count():
    assert len(_tools()) == 146
    assert {"trace_outline", "read_pdf", "import_mesh", "add_seam"} <= set(_tools())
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


# ---- calls with wrong arguments (class Server in app.py) ----------------------------
def _call(monkeypatch, tmp_path, name, args):
    """The answer (or the raised error) of a call through the server, and the jobs that reached Solid Edge's thread."""
    from solid_edge_mcp import app
    from solid_edge_mcp.core import reports, safety
    jobs = []

    class Worker:
        async def run(self, fn, retry_busy=True):
            jobs.append(fn)
            return {"document": "P", "done": 1}

    monkeypatch.setattr(app, "worker", Worker())
    monkeypatch.setattr(app, "CALLS_LOG", tmp_path / "calls.log")
    monkeypatch.setattr(safety, "ACTION_LOG", tmp_path / "actions.log")
    monkeypatch.setattr(reports, "LOG_DIR", tmp_path)
    try:
        return asyncio.run(server.mcp.call_tool(name, args)), jobs
    except Exception as e:  # noqa: BLE001
        return e, jobs


@pytest.mark.parametrize("args, says", [
    ({"document": "P", "name": "A", "path": [], "diameter": 5}, ["unknown argument(s) ['diameter']"]),
    ({"document": "P"}, ["missing argument(s) ['name', 'path']"]),
    ({"document": "P", "name": "A", "pth": []}, ["unknown argument(s) ['pth']", "missing argument(s) ['path']"]),
    (None, ["missing argument(s) ['document', 'name', 'path']"])])
def test_unknown_and_missing_arguments_are_refused(args, says, monkeypatch, tmp_path):
    from mcp.server.mcpserver.exceptions import ToolError
    e, jobs = _call(monkeypatch, tmp_path, "add_bar", args)
    assert isinstance(e, ToolError) and not jobs
    for text in [*says, "add_bar: ", "It takes ['document', 'name', 'path', 'size'", "Nothing was done."]:
        assert text in str(e)


def test_a_right_call_goes_through_and_an_unknown_tool_does_not(monkeypatch, tmp_path):
    r, jobs = _call(monkeypatch, tmp_path, "add_bar", {"document": "P", "name": "A", "path": [[0, 0, 0], [0, 0, 9]], "size": 5})
    assert len(jobs) == 1 and '"done": 1' in r.content[0].text
    e, jobs = _call(monkeypatch, tmp_path, "add_barr", {"document": "P"})
    assert "Unknown tool: add_barr" in str(e) and not jobs


def test_the_reason_of_a_refusal_in_the_tools_own_lines_arrives(monkeypatch, tmp_path):
    e, jobs = _call(monkeypatch, tmp_path, "curve_3d", {"document": "P", "points": [[1, 2]]})
    assert not jobs and "each point needs 3 coordinates" in str(e)
    assert "curve_3d" in (tmp_path / "problems.log").read_text(encoding="utf-8")


def test_calls_refused_for_their_arguments_are_logged(monkeypatch, tmp_path):
    _call(monkeypatch, tmp_path, "add_bar", {"document": "P", "diameter": 5})
    assert "diameter" in (tmp_path / "problems.log").read_text(encoding="utf-8")
