"""Lessons from the panel chats of 2026-12-24 (fake COM objects, no Solid Edge)."""
import asyncio
import re
from types import SimpleNamespace as NS

import pytest

from solid_edge_mcp import app as srv
from solid_edge_mcp import server
from solid_edge_mcp.core import environment, front, safety
from solid_edge_mcp.se import design, watch
from solid_edge_mcp.se import draft_annot as da

E_FAIL = "(-2147352567, 'Exception occurred.', (0, None, None, None, 0, -2147467259), None)"


# ---- instructions: Claude Code passes on only the first 4,096 characters (gotchas G84) ---------------------------
def test_instructions_fit_what_claude_code_passes_on():
    assert len(server.mcp.instructions) <= 4096


def test_instructions_name_only_real_tools():
    tools = {t.name for t in asyncio.run(server.mcp.list_tools())}
    named = set(re.findall(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b", server.mcp.instructions))
    args_and_fields = {"bodies_now", "changed_outside_server", "dry_run", "copy_name", "use_selection", "cut_bodies", "show_only",
                       "plane_id"}
    assert named - tools - args_and_fields == set()


# ---- modeling in a part that is not the active document (gotchas G85) --------------------------------------------
def _write(monkeypatch, tmp_path, active, error, target_type=1):
    part = NS(Name="Part5", Type=target_type)
    se = NS(ActiveDocument=part if active == "Part5" else NS(Name=active))

    class Worker:
        async def run(self, fn, retry_busy=True):
            return fn(se)

    def fail(app):
        raise error
    monkeypatch.setattr(srv, "worker", Worker())
    monkeypatch.setattr(srv, "resolve_document", lambda app, name: part)
    monkeypatch.setattr(srv, "log_problem", lambda *a: None)
    monkeypatch.setattr(srv, "CALLS_LOG", tmp_path / "calls.log")
    monkeypatch.setattr(safety, "ACTION_LOG", tmp_path / "actions.log")
    monkeypatch.setattr(environment, "current", lambda app: "online")
    monkeypatch.setattr(watch, "compare", lambda app, doc: None)
    monkeypatch.setattr(watch, "remember", lambda app, doc: None)
    with pytest.raises(Exception) as e:
        asyncio.run(srv._write(fail, "extrude", {"document": "Part5"}))
    return str(e.value)


def test_failure_in_a_part_that_is_not_active_says_which_one_to_activate(monkeypatch, tmp_path):
    msg = _write(monkeypatch, tmp_path, "Draft4", RuntimeError(f"Failed at panel 'A': {E_FAIL}"))
    assert "Part5 could not be made the active document" in msg and "Draft4" in msg and "-2147467259" in msg


@pytest.mark.parametrize("active, error, target_type", [
    ("Part5", RuntimeError(E_FAIL), 1),                 # the part IS active: another cause
    ("Draft4", ValueError("distance must be > 0"), 1),  # not Solid Edge's refusal
    ("Part9", RuntimeError(E_FAIL), 2),                 # a drawing: not proven there
])
def test_other_failures_keep_their_own_message(monkeypatch, tmp_path, active, error, target_type):
    assert "the active document" not in _write(monkeypatch, tmp_path, active, error, target_type)


class _Doc:
    def __init__(self, app, name, type_=1):
        self.app, self.Name, self.FullName, self.Type = app, name, name, type_

    def Activate(self):   # noqa: N802
        self.app.ActiveDocument = self


class _Se:
    def __init__(self):
        self.docs = [_Doc(self, "Part5"), _Doc(self, "Draft4", 2), _Doc(self, "Part9")]
        self.ActiveDocument = self.docs[1]
        self.Documents = NS(Count=3, Item=lambda i: self.docs[i - 1])


def test_the_part_comes_to_the_front_and_the_users_window_comes_back():
    se = _Se()
    assert front.bring(se, se.docs[0]) and se.ActiveDocument.Name == "Part5"
    assert not front.bring(se, se.docs[0])                               # the next step of a batch
    assert front.give_back(se) == "Draft4" and se.ActiveDocument.Name == "Draft4"
    assert front.give_back(se) is None                                    # only once


def test_a_user_who_went_elsewhere_meanwhile_stays_there():
    se = _Se()
    front.bring(se, se.docs[0])
    se.ActiveDocument = se.docs[2]
    assert front.give_back(se) is None and se.ActiveDocument.Name == "Part9"


def test_a_window_the_user_closed_is_not_missed():
    se = _Se()
    front.bring(se, se.docs[0])
    del se.docs[1]
    se.Documents.Count = 2
    assert front.give_back(se) is None and se.ActiveDocument.Name == "Part5"


# ---- edit_body: a refused move leaves the part as it was -----------------------------------------------------------
class _Part:
    FullName = "P"

    def __init__(self, undo_works=True):
        self.boxes = {"BLOCK": ([0, 0, 0], [10, 10, 10], 1000.0), "OTHER": ([20, 0, 0], [30, 10, 10], 1000.0)}
        self.start, self.steps, self.undone, self.undo_works = dict(self.boxes), 7, [], undo_works

    def SuspendLiveRules(self, on):   # noqa: N802
        pass

    def UndoTransactionCount(self):   # noqa: N802
        return self.steps

    def Undo(self, n):   # noqa: N802
        self.undone.append(n)
        self.steps -= n
        if self.undo_works:
            self.boxes = dict(self.start)


@pytest.fixture
def refused_edit(monkeypatch):
    def run(part, lose_body=True, steps=2):
        def edit(doc, *a):
            doc.steps += steps
            if lose_body:
                del doc.boxes["BLOCK"]
            raise RuntimeError("Solid Edge refused the face move")
        monkeypatch.setattr(design.part, "_require_sync", lambda doc: None)
        monkeypatch.setattr(design, "_all_boxes", lambda doc: dict(doc.boxes))
        monkeypatch.setattr(design, "_edit_body", edit)
        with pytest.raises(RuntimeError) as e:
            design.edit_body(part, "BLOCK", "mm", [1, 0, 0])
        return str(e.value)
    return run


def test_refused_edit_puts_a_lost_body_back(refused_edit):
    part = _Part()
    msg = refused_edit(part)
    assert part.undone == [2] and part.boxes == part.start and "put back" in msg and "refused the face move" in msg


def test_refused_edit_never_undoes_the_users_own_steps(refused_edit):
    part = _Part()
    msg = refused_edit(part, steps=0)
    assert part.undone == [] and "BLOCK" in msg and "Undo" in msg


def test_refused_edit_that_changed_nothing_undoes_nothing(refused_edit):
    part = _Part()
    assert refused_edit(part, lose_body=False) == "Solid Edge refused the face move" and part.undone == []


def test_refused_edit_says_so_when_undo_does_not_help(refused_edit):
    part = _Part(undo_works=False)
    msg = refused_edit(part)
    assert "BLOCK" in msg and "put back" not in msg


# ---- callouts: break line toward the arrow, as the user draws them (gotchas G86) -----------------------------------
@pytest.mark.parametrize("text_x, direction, point", [(80, 0, 0), (20, 2, 4)])   # text right / left of the arrow at 50
def test_break_line_leaves_the_text_on_the_side_of_the_arrow(text_x, direction, point):
    c = NS(BreakLine=False)
    da.set_break_line(c, True, text_x, 50)
    assert (c.BreakLine, c.CalloutBalloonBreaklineDirection, c.CalloutLeaderTextConnectionPoint) == (True, direction, point)


def test_break_line_off_touches_nothing_else():
    c = NS(BreakLine=True)
    da.set_break_line(c, False, 80, 50)
    assert vars(c) == {"BreakLine": False}


def test_add_annotation_has_break_line_on_by_default():
    tool = next(t for t in asyncio.run(server.mcp.list_tools()) if t.name == "add_annotation")
    assert tool.input_schema["properties"]["break_line"]["default"] is True
