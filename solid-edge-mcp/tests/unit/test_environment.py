"""Environment policy (no Solid Edge needed). These rules protect Teamcenter data: keep them strict."""
from solid_edge_mcp.core import environment as env


def test_unreadable_caption_is_online():
    assert env.from_caption(None) == env.ONLINE


def test_caption_detection():
    assert env.from_caption("Solid Edge 2026 - Teamcenter") == env.ONLINE
    assert env.from_caption("Solid Edge 2026 - TEAMCENTER offline mode") == env.ONLINE
    assert env.from_caption("Solid Edge 2026") == env.OFFLINE


def test_online_refuses_save_close_properties_export():
    for action in ("save", "close", "file_properties", "export"):
        assert not env.allowed(env.ONLINE, action), action
    assert env.allowed(env.ONLINE, "new_part") and env.allowed(env.ONLINE, "modify")


def test_offline_allows_every_action():
    assert all(env.allowed(env.OFFLINE, a) for a in env.ACTIONS)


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


# ---- allow_editing (user decision 2026-12-02): saved / Teamcenter parts, online, after the user's yes ----
import pytest  # noqa: E402

from solid_edge_mcp.core import safety  # noqa: E402


class _Ole:
    pass


class _Doc:
    def __init__(self, full=r"C:\Users\x\AppData\Roaming\Siemens\Solid Edge\SEEC\a\123.par", read_only=False):
        self.FullName, self.Path = full, full.rsplit("\\", 1)[0]
        self.Name, self.Type, self.ReadOnly = full.rsplit("\\", 1)[1], 1, read_only
        self._oleobj_ = _Ole()


TC = _App("Solid Edge 2026 - Teamcenter")


def test_saved_part_refused_online_until_granted():
    doc = _Doc()
    with pytest.raises(safety.WriteRefused, match="allow_editing"):
        safety.require_scratch(TC, doc)
    assert safety.edit_problem(TC, doc) is None
    safety.grant_edit(doc)
    try:
        assert safety.require_scratch(TC, doc) == doc.FullName
        for action in ("save", "close", "file_properties", "export"):   # the grant is "modify" only
            with pytest.raises(safety.WriteRefused):
                safety.require_scratch(TC, doc, action)
        other = _Doc()                                       # same path, another document object -> no grant
        with pytest.raises(safety.WriteRefused):
            safety.require_scratch(TC, other)
    finally:
        safety.revoke_edit(doc)
    with pytest.raises(safety.WriteRefused):
        safety.require_scratch(TC, doc)


def test_grant_refused_offline_and_read_only():
    assert "ONLINE" in safety.edit_problem(_App("Solid Edge 2026"), _Doc())
    assert "checks it out" in safety.edit_problem(TC, _Doc(read_only=True))
