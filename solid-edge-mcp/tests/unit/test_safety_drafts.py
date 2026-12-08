"""Drafts under the safety rules (no Solid Edge; fake documents). User decision 2026-12-08: drawings follow the
same rules as parts - never-saved drafts are writable, saved Teamcenter drafts only under the edit grant and only
when checked out (not read-only)."""
from types import SimpleNamespace

import pytest

from solid_edge_mcp.core import environment as env
from solid_edge_mcp.core import safety

ONLINE_APP = SimpleNamespace(Caption="Solid Edge 2026 - Teamcenter")
CACHE = r"C:\Users\x\AppData\Roaming\Siemens\Solid Edge\SEEC"


def _doc(path="", name="Draft3", type_=2, read_only=False):
    full = f"{path}\\{name}" if path else name
    return SimpleNamespace(Path=path, FullName=full, Name=name, Type=type_, ReadOnly=read_only)


@pytest.fixture(autouse=True)
def _cache(monkeypatch):
    monkeypatch.setattr(safety, "seec_cache_path", lambda: CACHE)
    monkeypatch.setattr(safety, "has_edit_grant", lambda app: False)


def test_new_drawing_allowed_in_both_environments():
    assert env.allowed(env.ONLINE, "new_drawing") and env.allowed(env.OFFLINE, "new_drawing")


def test_is_unsaved_draft():
    assert safety.is_unsaved_draft(_doc())
    assert not safety.is_unsaved_draft(_doc(path=CACHE + r"\tc", name="X.dft"))
    assert not safety.is_unsaved_draft(_doc(name="Part3", type_=1))


def test_unsaved_draft_writable_online():
    assert safety.require_scratch(ONLINE_APP, _doc()) == "Draft3"


def test_saved_tc_draft_refused_without_grant():
    with pytest.raises(safety.WriteRefused):
        safety.require_scratch(ONLINE_APP, _doc(path=CACHE + r"\tc", name="A.dft"))


def test_saved_tc_draft_writable_with_grant(monkeypatch):
    monkeypatch.setattr(safety, "has_edit_grant", lambda app: True)
    d = _doc(path=CACHE + r"\tc", name="A.dft")
    assert safety.require_scratch(ONLINE_APP, d) == d.FullName


def test_read_only_tc_draft_refused_with_grant(monkeypatch):
    monkeypatch.setattr(safety, "has_edit_grant", lambda app: True)
    with pytest.raises(safety.WriteRefused, match="read-only"):
        safety.require_scratch(ONLINE_APP, _doc(path=CACHE + r"\tc", name="A.dft", read_only=True))


def test_saved_assembly_refused_with_grant(monkeypatch):
    monkeypatch.setattr(safety, "has_edit_grant", lambda app: True)
    with pytest.raises(safety.WriteRefused, match="not a part or drawing"):
        safety.require_scratch(ONLINE_APP, _doc(path=CACHE + r"\tc", name="A.asm", type_=3))
