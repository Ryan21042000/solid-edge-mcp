"""Open a file FROM THE SCRATCH FOLDER in the running Solid Edge (refuses anything else).
Usage: .venv\\Scripts\\python.exe explore\\open_scratch.py C:\\SE_MCP_Scratch\\<file>.par"""
from __future__ import annotations

import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode  # noqa: E402

SCRATCH = Path(r"C:\SE_MCP_Scratch").resolve()


def run(app, path: str):
    require_no_teamcenter_mode(app)
    p = Path(path).resolve()
    if SCRATCH not in p.parents or not p.is_file():
        raise ValueError(f"Only existing files in {SCRATCH} may be opened here: {p}")
    with quiet_alerts(app):
        doc = app.Documents.Open(str(p))
    return doc.FullName


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(w.submit(lambda app: run(app, sys.argv[1]), retry_busy=False).result())
    finally:
        w.stop()
