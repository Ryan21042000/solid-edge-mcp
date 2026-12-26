"""Environment policy (no Solid Edge needed). These rules protect Teamcenter data: keep them strict."""
from solid_edge_mcp.core import environment as env


def test_unreadable_caption_is_online():
    assert env.from_caption(None) == env.ONLINE


def test_caption_detection():
    assert env.from_caption("Solid Edge 2026 - Teamcenter") == env.ONLINE
    assert env.from_caption("Solid Edge 2026 - TEAMCENTER offline mode") == env.ONLINE
    assert env.from_caption("Solid Edge 2026") == env.OFFLINE


class App:
    """Solid Edge as seen by environment.current."""
    def __init__(self, caption, mode):
        self.Caption, self.mode = caption, mode

    @property
    def SolidEdgeTCE(self):
        if self.mode is None:
            raise OSError("no Teamcenter client")
        return self

    def GetTeamCenterMode(self):
        return self.mode


def test_solid_edge_s_own_word_counts_when_the_caption_is_behind():
    """2026-12-26: mode switched on by a program, caption still 'Solid Edge 2026' = the server would have saved."""
    for caption, mode, want in [("Solid Edge 2026", True, env.ONLINE), ("Solid Edge 2026", (True,), env.ONLINE), ("Solid Edge 2026", -1, env.ONLINE),
                                ("Solid Edge 2026", False, env.OFFLINE), ("Solid Edge 2026", None, env.OFFLINE),
                                ("Solid Edge 2026 - Teamcenter", False, env.ONLINE), ("Solid Edge 2026 - Teamcenter", None, env.ONLINE)]:
        assert env.current(App(caption, mode)) == want, (caption, mode)


def test_only_environment_reads_the_caption():
    from pathlib import Path
    src = Path(env.__file__).parent.parent
    assert [p.name for p in src.rglob("*.py") if "from_caption(" in p.read_text("utf-8")] == ["environment.py"]


def test_online_refuses_save_close_properties_export():
    for action in ("save", "close", "file_properties", "export"):
        assert not env.allowed(env.ONLINE, action), action
    assert env.allowed(env.ONLINE, "new_part") and env.allowed(env.ONLINE, "modify")


def test_offline_allows_every_action():
    # except opening from Teamcenter, which needs Teamcenter on
    assert all(env.allowed(env.OFFLINE, a) for a in env.ACTIONS if a != "open_document")


def test_open_document_online_only():
    assert env.allowed("online", "open_document")
    assert not env.allowed("offline", "open_document")
    assert "needs Teamcenter on" in env.refusal("offline", "open_document", "open_from_teamcenter")


def test_unknown_action_is_refused():
    assert not env.allowed(env.OFFLINE, "check_in")


class _App:
    def __init__(self, caption=None, fail=False):
        self._caption, self._fail = caption, fail

    @property
    def Caption(self):  # noqa: N802  (COM name)
        if self._fail:
            raise RuntimeError("COM error")
        return self._caption


def test_current_errs_on_the_safe_side():
    assert env.current(_App(fail=True)) == env.ONLINE
    assert env.current(_App("Solid Edge 2026")) == env.OFFLINE


def test_refusal_names_the_way_out():
    msg = env.refusal(env.ONLINE, "export", "export")
    assert "OFFLINE" in msg and "'export'" in msg


# ---- allow_editing: saved / Teamcenter parts, online, after the user's yes (2026-12-02); since 2026-12-04 ONE yes
# per Solid Edge session (a grant file tied to the Solid Edge process) covers every checked-out part, all chats ----
import pytest  # noqa: E402

from solid_edge_mcp.core import safety  # noqa: E402

TC = _App("Solid Edge 2026 - Teamcenter")


class _Doc:
    def __init__(self, full=r"C:\Users\x\AppData\Roaming\Siemens\Solid Edge\SEEC\a\123.par", read_only=False,
                 dtype=1):
        self.FullName, self.Path = full, full.rsplit("\\", 1)[0]
        self.Name, self.Type, self.ReadOnly = full.rsplit("\\", 1)[1], dtype, read_only
        self.Application = TC


@pytest.fixture
def se_session(tmp_path, monkeypatch):
    """A fake Solid Edge run: grant file in tmp, session id switchable (= Solid Edge restarted)."""
    run = {"id": "100@2026-12-04T08:00:00"}
    monkeypatch.setattr(safety, "EDIT_GRANT_FILE", tmp_path / "edit_grant.json")
    monkeypatch.setattr(safety, "solid_edge_session_id", lambda app: run["id"])
    return run


def test_saved_part_refused_online_until_granted(se_session):
    doc = _Doc()
    with pytest.raises(safety.WriteRefused, match="allow_editing"):
        safety.require_scratch(TC, doc)
    assert safety.edit_problem(TC, doc) is None
    safety.grant_edit(TC, doc.Name)
    assert safety.require_scratch(TC, doc) == doc.FullName
    other = _Doc(r"C:\Users\x\AppData\Roaming\Siemens\Solid Edge\SEEC\b\456.par")   # one yes covers every part
    assert safety.require_scratch(TC, other) == other.FullName
    assert safety.server_may_modify(env.ONLINE, other)
    for action in ("save", "close", "file_properties", "export"):   # the grant is "modify" only
        with pytest.raises(safety.WriteRefused):
            safety.require_scratch(TC, doc, action)
    assert safety.revoke_edit()
    with pytest.raises(safety.WriteRefused):
        safety.require_scratch(TC, doc)


def test_grant_ends_when_solid_edge_restarts(se_session):
    safety.grant_edit(TC)
    assert safety.has_edit_grant(TC)
    se_session["id"] = "200@2026-12-04T13:00:00"       # another Solid Edge run
    assert not safety.has_edit_grant(TC)
    with pytest.raises(safety.WriteRefused, match="allow_editing"):
        safety.require_scratch(TC, _Doc())


def test_grant_still_refuses_read_only_and_non_parts(se_session):
    safety.grant_edit(TC)
    with pytest.raises(safety.WriteRefused, match="checks it out"):
        safety.require_scratch(TC, _Doc(read_only=True))
    with pytest.raises(safety.WriteRefused, match="not a part"):
        safety.require_scratch(TC, _Doc(r"C:\x\SEEC\a\1.asm", dtype=3))
    assert not safety.server_may_modify(env.ONLINE, _Doc(read_only=True))


def test_grant_refused_offline_and_read_only():
    assert "ONLINE" in safety.edit_problem(_App("Solid Edge 2026"), _Doc())
    assert "ONLINE" in safety.edit_problem(_App("Solid Edge 2026"))
    assert "checks it out" in safety.edit_problem(TC, _Doc(read_only=True))


def test_no_grant_file_means_no_grant(se_session):
    assert safety.edit_grant(TC) is None and not safety.revoke_edit()
