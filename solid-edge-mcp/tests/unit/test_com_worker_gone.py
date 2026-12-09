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
