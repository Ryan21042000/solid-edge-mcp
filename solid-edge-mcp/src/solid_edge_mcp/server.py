"""Solid Edge MCP server entry point (stdio): `python -m solid_edge_mcp` or the `solid-edge-mcp` command.

Tools live in tools/*, shared objects in app.py. Tests use `server.mcp` / `server.worker`.
"""
from __future__ import annotations

import os

from . import tools  # noqa: F401  (registers every tool)
from .app import _NO_AUTO_FIT, AUTO_FIT, log, mcp, worker  # noqa: F401  (re-exported for tests)


def main() -> None:
    log.info("starting solid-edge MCP server (pid %s)", os.getpid())
    worker.start()
    try:
        mcp.run("stdio")
    finally:
        worker.stop()
        log.info("stopped")


if __name__ == "__main__":
    main()
