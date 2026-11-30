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
