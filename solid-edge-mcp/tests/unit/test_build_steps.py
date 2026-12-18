"""build_steps without Solid Edge: validation, document/units fill-in, stop-on-error, `only` rebuild order."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from solid_edge_mcp import app, server  # noqa: F401  (server registers every tool)
from solid_edge_mcp.tools import batch


def _run(**kw):
    return asyncio.run(batch.build_steps(**kw))


def test_bad_steps_change_nothing():
    out = _run(document="P.par", steps=[{"tool": "add_body", "name": "A"},
                                        {"tool": "no_such_tool"},
                                        {"tool": "add_body", "nmae": "B"},
                                        {"tool": "new_part", "template": "x"},
                                        {"tool": "add_body", "name": "C", "document": "Other.par"}])
    assert out["ran"] == 0
    joined = " | ".join(out["problems"])
    assert "unknown tool 'no_such_tool'" in joined and "['nmae']" in joined
    assert "new_part can't run" in joined and "don't pass another one" in joined


def test_validate_only_fills_document_and_units():
    out = _run(document="P.par", units="in", validate_only=True,
               steps=[{"tool": "add_body", "name": "A", "label": "case"},
                      {"tool": "add_panel", "x_mm": 0, "y_mm": 0, "z_mm": 0, "width_mm": 1, "depth_mm": 1, "height_mm": 1}])
    assert out["valid"] and out["plan"][0] == "1. add_body case"
    calls, problems = batch._prepare([{"tool": "add_panel", "x_mm": 0, "y_mm": 0, "z_mm": 0, "width_mm": 1, "depth_mm": 1,
                                       "height_mm": 1}], "P.par", "in", asyncio.run(batch._schemas()))
    assert not problems and calls[0]["args"]["document"] == "P.par" and "units" not in calls[0]["args"]


def test_inch_batch_reaches_sketch_extrude_and_round():
    """0.6.2: sketch_* / extrude / add_round take units, so one units='in' covers the whole batch."""
    steps = [{"tool": "sketch_rectangle", "plane": "top", "x": 0, "y": 0, "width": 2, "height": 3},
             {"tool": "sketch_circle", "plane": "top", "cx": 0, "cy": 0, "diameter": 1},
             {"tool": "sketch_from_points", "plane": "top", "points": [[0, 0], [1, 0], [1, 1]]},
             {"tool": "extrude", "profile_id": "P1", "distance": 0.75},
             {"tool": "add_round", "body": "A", "radius": 0.125},
             {"tool": "extrude", "profile_id": "P2", "distance": 10, "units": "mm"}]
    calls, problems = batch._prepare(steps, "P.par", "in", asyncio.run(batch._schemas()))
    assert not problems
    assert [c["args"]["units"] for c in calls] == ["in", "in", "in", "in", "in", "mm"]
    old, problems = batch._prepare([{"tool": "extrude", "profile_id": "P1", "distance_mm": 5}], "P.par", "in",
                                   asyncio.run(batch._schemas()))
    assert problems and "distance_mm" in " ".join(problems)


class FakeCalls:
    """Stands in for mcp.call_tool: records calls, fails the tools in `fail`."""

    def __init__(self, fail=(), bodies=()):
        self.calls, self.fail, self.bodies = [], set(fail), list(bodies)

    async def __call__(self, name, args, context=None):
        self.calls.append((name, args))
        if name in self.fail:
            return SimpleNamespace(is_error=True, content=[SimpleNamespace(type="text", text=f"{name} broke")])
        payload = {"design_bodies": [{"name": b} for b in self.bodies]} if name == "list_bodies" else {"ok": name}
        return SimpleNamespace(is_error=False, content=[SimpleNamespace(type="text", text=json.dumps(payload))])


@pytest.fixture
def fake(monkeypatch):
    def make(**kw):
        f = FakeCalls(**kw)
        monkeypatch.setattr(app.mcp, "call_tool", f)
        return f
    return make


STEPS = [{"tool": "add_body", "name": "A"}, {"tool": "rename_body", "old_name": "A", "new_name": "B"},
         {"tool": "add_body", "name": "C"}]


def test_stops_at_first_error(fake):
    f = fake(fail={"rename_body"})
    out = _run(document="P.par", steps=STEPS, check=False)
    assert out["ran"] == 2 and out["stopped_at"] == 2 and out["failed"] == [2]
    assert out["steps"][1]["error"] == "rename_body broke" and out["not_run"] == ["3. add_body C"]
    assert [c[0] for c in f.calls] == ["add_body", "rename_body"]


def test_optional_step_does_not_stop(fake):
    fake(fail={"rename_body"})
    steps = [STEPS[0], dict(STEPS[1], optional=True), STEPS[2]]
    out = _run(document="P.par", steps=steps, check=False)
    assert out["ran"] == 3 and out["failed"] == [2] and out["steps"][1]["optional"] and "stopped_at" not in out


def test_continue_and_check(fake):
    f = fake(fail={"rename_body"})
    out = _run(document="P.par", steps=STEPS, stop_on_error=False, expected_size=[1, 2, 3], units="in")
    assert out["ran"] == 3 and out["failed"] == [2]
    assert f.calls[-1] == ("check_design", {"document": "P.par", "units": "in", "expected_size": [1, 2, 3]})


def test_step_references(fake):
    f = fake()
    steps = [{"tool": "add_body", "name": "A"},
             {"tool": "sketch_circle", "plane": "top", "cx": 0, "cy": 0, "diameter": 10},
             {"tool": "extrude", "profile_id": "$2.ok", "distance": 5}]
    out = _run(document="P.par", steps=steps, check=False)
    assert out["ran"] == 3 and not out["failed"]
    assert f.calls[2][1]["profile_id"] == "sketch_circle"          # FakeCalls returns {"ok": <tool>}
    bad = _run(document="P.par", steps=[{"tool": "extrude", "profile_id": "$1.x", "distance": 5}])
    assert "EARLIER" in bad["problems"][0]
    miss = _run(document="P.par", check=False, steps=steps[:2] + [dict(steps[2], profile_id="$2.nope")])
    assert miss["failed"] == [3] and "has no 'nope'" in miss["steps"][2]["error"]


def test_only_follows_add_body_and_references(fake):
    f = fake(bodies=["A", "B", "C"])
    steps = [{"tool": "add_body", "name": "A"},
             {"tool": "sketch_circle", "plane": "top", "cx": 0, "cy": 0, "diameter": 10},
             {"tool": "extrude", "profile_id": "$2.ok", "distance": 5},
             {"tool": "mirror_body", "body": "A", "new_name": "B"},
             {"tool": "add_body", "name": "C"}]
    out = _run(document="P.par", steps=steps, only=["A"], check=False)
    assert out["rebuilt"] == ["A", "B"] and [s["n"] for s in out["steps"]] == [1, 2, 3, 4]


def test_steps_file(fake, tmp_path):
    f = fake()
    p = tmp_path / "steps.json"
    p.write_text(json.dumps({"steps": STEPS}), encoding="utf-8")
    out = _run(document="P.par", steps_file=str(p), check=False)
    assert out["ran"] == 3 and [c[0] for c in f.calls] == ["add_body", "rename_body", "add_body"]
    with pytest.raises(Exception, match="either"):
        _run(document="P.par")
    with pytest.raises(Exception, match=r"\.json"):
        _run(document="P.par", steps_file=str(tmp_path / "x.txt"))


def test_only_rebuilds_just_the_named_panels(fake):
    f = fake(bodies=["P1", "P2", "P3"])
    steps = [{"tool": "add_panels", "panels": [{"name": n} for n in ("P1", "P2", "P3")]}]
    out = _run(document="P.par", steps=steps, only=["P2"], check=False)
    assert out["rebuilt"] == ["P2"]
    assert f.calls[-1] == ("add_panels", {"document": "P.par", "panels": [{"name": "P2"}]})


def test_only_stops_when_delete_keeps_the_body(fake, monkeypatch):
    f = fake(bodies=["A", "C"])
    orig = f.__call__

    async def kept(name, args, context=None):
        if name == "delete_body":
            f.calls.append((name, args))
            return SimpleNamespace(is_error=False, content=[SimpleNamespace(
                type="text", text=json.dumps({"body_removed": False, "deleted_features": ["Round 1"]}))])
        return await orig(name, args, context)
    monkeypatch.setattr(app.mcp, "call_tool", kept)
    out = _run(document="P.par", steps=STEPS, only=["C"], check=False)
    assert out["ran"] == 0 and "left 'C' in the part" in out["problems"][0]
    assert [c[0] for c in f.calls] == ["list_bodies", "delete_body"]


def test_only_deletes_then_reruns(fake):
    f = fake(bodies=["A", "C"])
    out = _run(document="P.par", steps=STEPS, only=["C"], check=False)
    assert out["rebuilt"] == ["C"] and out["ran"] == 1
    assert [c[0] for c in f.calls] == ["list_bodies", "delete_body", "add_body"]
    assert f.calls[1][1] == {"document": "P.par", "body": "C", "dry_run": False}


# ---- preview=true: the build sketch (pure Python, Solid Edge never touched) ------------------------------------
SKETCH_STEPS = [{"tool": "add_panels", "panels": [{"name": "BASE", "x": -12, "y": -10, "z": 0, "width": 24,
                                                   "depth": 20, "height": 30}]},
                {"tool": "add_body", "name": "TOP"},
                {"tool": "sketch_rectangle", "plane": "top", "offset": 30, "x": -12, "y": -10, "width": 24,
                 "height": 20},
                {"tool": "extrude", "profile_id": "$3.profile_id", "distance": 1},
                {"tool": "add_round", "body": "TOP", "radius": 0.25, "optional": True}]


@pytest.fixture
def no_solid_edge(monkeypatch, tmp_path):
    async def boom(*a, **k):
        raise AssertionError("preview touched the COM worker")
    monkeypatch.setattr(app.worker, "run", boom)
    monkeypatch.setattr("solid_edge_mcp.preview.render.PREVIEW_DIR", tmp_path / "previews")
    monkeypatch.setattr("solid_edge_mcp.preview.popup.show", lambda page: False)   # no real windows in tests
    return tmp_path


def test_preview_draws_and_never_touches_solid_edge(no_solid_edge):
    out = _run(steps=SKETCH_STEPS, units="in", preview=True)
    assert isinstance(out, list) and len(out) == 2
    info = json.loads(out[1])
    assert info["preview"] is True and info["units"] == "in"
    assert info["bodies"]["TOP"] == [-12, -10, 30, 12, 10, 31] and info["overall"] == [24, 20, 31]
    assert [d["tool"] for d in info["not_drawn"]] == ["add_round"]
    assert "nothing was built" in info["note"].lower()
    assert (no_solid_edge / "previews").exists()


def test_preview_with_steps_file(no_solid_edge):
    p = no_solid_edge / "steps.json"
    p.write_text(json.dumps({"steps": SKETCH_STEPS}), encoding="utf-8")
    info = json.loads(_run(steps_file=str(p), units="in", preview=True)[1])
    assert sorted(info["bodies"]) == ["BASE", "TOP"]


def test_preview_bad_list_reports_problems(no_solid_edge):
    out = _run(steps=[{"tool": "no_such_tool"}], preview=True)
    assert isinstance(out, list) and len(out) == 1
    info = json.loads(out[0])
    assert info["preview"] is True and "unknown tool 'no_such_tool'" in " ".join(info["problems"])
    assert not (no_solid_edge / "previews").exists()


def test_normal_build_needs_document():
    with pytest.raises(Exception, match="document"):
        _run(steps=SKETCH_STEPS, validate_only=True)


def test_normal_build_result_unchanged_over_mcp():
    r = asyncio.run(app.mcp.call_tool("build_steps", {"document": "P.par", "validate_only": True,
                                                      "steps": [{"tool": "add_body", "name": "A"}]}))
    assert r.structured_content is None and len(r.content) == 1
    assert json.loads(r.content[0].text) == {"document": "P.par", "valid": True, "steps": 1,
                                             "plan": ["1. add_body A"]}


def test_preview_over_mcp_gives_image_and_text(no_solid_edge):
    r = asyncio.run(app.mcp.call_tool("build_steps", {"steps": SKETCH_STEPS, "units": "in", "preview": True}))
    assert [c.type for c in r.content] == ["image", "text"]
    assert json.loads(r.content[1].text)["overall"] == [24, 20, 31]


def test_preview_render_failure_is_a_clear_tool_error(no_solid_edge, monkeypatch):
    def broken(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr("solid_edge_mcp.preview.render.render", broken)
    seen = []
    monkeypatch.setattr(batch, "_log_problem", lambda e, tool, args: seen.append(tool))
    with pytest.raises(batch.ToolError, match="disk full"):
        _run(steps=SKETCH_STEPS, preview=True)
    assert seen == ["build_steps"]



def test_preview_opens_the_popup(no_solid_edge, monkeypatch):
    shown = []
    monkeypatch.setattr("solid_edge_mcp.preview.popup.show", lambda p: shown.append(p) or True)
    info = json.loads(_run(steps=SKETCH_STEPS, units="in", preview=True)[1])
    assert info["popup"] is True and len(shown) == 1
    assert str(shown[0]) == info["animation"] and shown[0].suffix == ".html"
