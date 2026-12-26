"""A lost / stale COM connection: reads re-attach and run again, writes are NEVER run twice."""
import concurrent.futures

import pytest
import pywintypes

from solid_edge_mcp.core import com_worker as W


def _job(retry_busy: bool):
    calls = []

    def fn(app):
        calls.append(app)
        if len(calls) == 1:
            raise pywintypes.com_error(W.RPC_E_DISCONNECTED, "disconnected", None, None)
        return {"ok": True}
    return fn, calls, W._Job(fn, concurrent.futures.Future(), retry_busy)


def _worker():
    w = W.ComWorker()
    w._get_app = lambda: "app"          # no Solid Edge
    return w


def test_read_job_reattaches_and_reruns():
    w = _worker()
    fn, calls, job = _job(retry_busy=True)
    w._execute(job)
    assert job.future.result() == {"ok": True} and len(calls) == 2


def test_write_job_is_not_rerun_after_a_disconnect():
    w = _worker()
    w._app = "old"
    fn, calls, job = _job(retry_busy=False)
    w._execute(job)
    with pytest.raises(W.SolidEdgeError):
        job.future.result()
    assert len(calls) == 1 and w._app is None     # re-attaches on the next call


class _App:
    def __init__(self, dead: bool):
        self.dead = dead

    @property
    def Caption(self):
        if self.dead:
            raise pywintypes.com_error(W.RPC_S_SERVER_UNAVAILABLE, "unavailable", None, None)
        return "Solid Edge"


@pytest.mark.parametrize("dead", [True, False])
def test_a_call_that_takes_solid_edge_down_says_so(dead):
    """0x80010105 = the call crashed in Solid Edge; only when Solid Edge no longer answers is the connection dropped."""
    w = _worker()
    w._app = _App(dead)

    def fn(app):
        raise pywintypes.com_error(W.RPC_E_SERVERFAULT, "The server threw an exception.", None, None)
    job = W._Job(fn, concurrent.futures.Future(), False)
    w._execute(job)
    with pytest.raises(W.SolidEdgeError) as e:
        job.future.result()
    assert (w._app is None) == dead and ("crashed" in (e.value.hint or "")) == dead


def test_a_file_that_takes_solid_edge_down_is_not_blamed(tmp_path, monkeypatch):
    from solid_edge_mcp.se import import3d
    f = tmp_path / "part.step"
    f.write_text("x")

    class App(_App):
        class Documents:
            Count = 0

            @staticmethod
            def OpenWithTemplate(*a):
                raise pywintypes.com_error(W.RPC_E_SERVERFAULT, "The server threw an exception.", None, None)
    monkeypatch.setattr(import3d, "require_allowed", lambda *a: "offline")
    monkeypatch.setattr(import3d.templates, "resolve_template", lambda *a, **k: tmp_path / "t.par")
    monkeypatch.setattr(import3d, "unique_scratch_path", lambda *a: tmp_path / "copy.step")
    monkeypatch.setattr(import3d, "quiet_alerts", lambda app: __import__("contextlib").nullcontext())
    with pytest.raises(pywintypes.com_error):
        import3d.open_3d_file(App(True), str(f), "t")
    with pytest.raises(RuntimeError, match="Try a STEP file"):
        import3d.open_3d_file(App(False), str(f), "t")


def test_nothing_found_is_an_error_not_an_endless_wait():
    import asyncio
    w = W.ComWorker()
    w._app = _App(True)
    job = W._Job(lambda app: next(iter(())), concurrent.futures.Future(), False)
    w._execute(job)

    async def wait():
        return await asyncio.wait_for(asyncio.wrap_future(job.future), 5)
    with pytest.raises(RuntimeError, match="Nothing found"):
        asyncio.run(wait())
