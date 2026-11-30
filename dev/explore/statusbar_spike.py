"""Spike (2026-11-30): can the server show progress text on Solid Edge's status bar? UI only, no document touched.
Reads Application.StatusBar, writes a test text, reads it back, restores the original."""
import time

from solid_edge_mcp.core.com_worker import ComWorker

w = ComWorker()
w.start()


def job(app):
    out = {}
    try:
        out["before"] = app.StatusBar
    except Exception as e:  # noqa: BLE001
        out["read_error"] = repr(e)
    try:
        app.StatusBar = "SE MCP test: step 1/3 - status bar spike"
        out["after_set"] = app.StatusBar
    except Exception as e:  # noqa: BLE001
        out["write_error"] = repr(e)
    return out


r = w.run_sync(job) if hasattr(w, "run_sync") else None
if r is None:
    import asyncio
    r = asyncio.run(w.run(job))
print(r)
time.sleep(3)  # leave the text visible a moment


def restore(app):
    app.StatusBar = ""
    return app.StatusBar


import asyncio  # noqa: E402
print("restored:", repr(asyncio.run(w.run(restore))))
w.stop()
