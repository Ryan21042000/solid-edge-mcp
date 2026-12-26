"""Subdivision bodies become normal ones before a tool runs that Solid Edge would refuse on them (G106): which tools, which bodies, what is said."""
import asyncio

import pytest

from solid_edge_mcp import app as srv
from solid_edge_mcp import server
from solid_edge_mcp.se import cage_bodies


def test_the_table_names_real_tools_and_real_arguments():
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    for tool, args in cage_bodies.TOOLS.items():
        assert set(args) <= set(tools[tool].input_schema["properties"]), tool
        assert not tools[tool].annotations.read_only_hint, tool


def test_which_bodies_a_call_works_on():
    named = cage_bodies.named
    assert named("subtract", {"targets": ["A", "B"], "tools": ["C"]}) == ["A", "B"]          # as the tool of a cut it may stay as it is
    assert named("extrude", {"body": None, "cut_bodies": ["A"]}) == ["A"]
    assert named("add_round", {"body": "A", "dry_run": True}) == [] and named("add_round", {"body": "A"}) == ["A"]
    assert named("move_faces", {"body": "A", "whole_body": True}) == []                      # moving takes the cage along
    assert named("move_faces", {"body": "A", "whole_body": True, "copy_name": "B"}) == ["A"]
    assert named("measure_bodies", {"body": "A"}) == [] and named("subd_move", {"document": "A"}) == []


def test_a_free_name():
    assert cage_bodies._free({"A"}, "A CAGE") == "A CAGE"
    assert cage_bodies._free({"a cage", "A CAGE 2"}, "A CAGE") == "A CAGE 3"


class Feature:
    Name = "Subdivision Feature_1"


@pytest.fixture
def part(monkeypatch):
    made = []
    monkeypatch.setattr(cage_bodies, "followers", lambda doc: {"SOFT": Feature(), "OTHER": Feature()})
    monkeypatch.setattr(cage_bodies, "make_normal", lambda doc, name, f: made.append(name) or f"{name} CAGE")
    return made


def test_only_the_named_ones_become_normal(part):
    said, = cage_bodies.loosen(None, "cut_boxes", {"targets": ["soft ", "BOX"]})
    assert part == ["SOFT"] and "'SOFT' is a normal body now" in said and "'SOFT CAGE'" in said and "feature='Subdivision Feature_1'" in said
    assert cage_bodies.loosen(None, "cut_boxes", {"targets": ["BOX"]}) == [] and part == ["SOFT"]


def test_nothing_is_looked_up_without_a_body(monkeypatch):
    monkeypatch.setattr(cage_bodies, "followers", lambda doc: 1 / 0)
    assert cage_bodies.loosen(None, "cut_boxes", {}) == []


class Worker:
    async def run(self, fn, retry_busy=True):
        return fn(None)


@pytest.fixture
def writes(monkeypatch, tmp_path, part):
    monkeypatch.setattr(srv, "worker", Worker())
    monkeypatch.setattr(srv, "CALLS_LOG", tmp_path / "calls.log")
    monkeypatch.setattr(srv, "log_action", lambda *a, **k: None)
    monkeypatch.setattr(srv, "log_problem", lambda *a, **k: None)
    monkeypatch.setattr(srv, "_scratch_doc", lambda app, doc: None)
    monkeypatch.setattr(srv.front, "give_back", lambda app: None)
    monkeypatch.setattr(srv.watch, "compare", lambda app, doc: None)
    monkeypatch.setattr(srv.watch, "remember", lambda app, doc: None)
    monkeypatch.setattr(srv.environment, "current", lambda app: "offline")
    return part


def test_the_result_says_what_became_of_the_cage(writes):
    r = asyncio.run(srv._write(lambda app: {"document": "P", "check": "ok"}, "split_body", {"document": "P", "body": "SOFT"}))
    assert r["cage"][0].startswith("'SOFT' is a normal body now") and writes == ["SOFT"]
    r = asyncio.run(srv._write(lambda app: {"document": "P", "check": "ok"}, "split_body", {"document": "P", "body": "BOX"}))
    assert "cage" not in r


def test_an_error_after_it_says_so_too(writes):
    def fail(app):
        raise ValueError("The cut does not cross 'SOFT'.")
    with pytest.raises(Exception, match=r"does not cross 'SOFT'\. Before that: 'SOFT' is a normal body now"):
        asyncio.run(srv._write(fail, "split_body", {"document": "P", "body": "SOFT"}))
