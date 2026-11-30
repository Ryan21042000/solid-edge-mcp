# Changelog

The server is under construction; versions are internal milestones, not releases.

## 0.1.0 - 2026-11-30

Restructured into an installable package (no tool changes: the 52 tools, their arguments and descriptions are
identical to the previous `server.py`).

- `src/solid_edge_mcp/` package: `server.py` (entry point), `app.py` (shared objects), `tools/` (tools split by
  area), `core/` (COM worker, safety, environments, units, paths), `se/` (Solid Edge operations).
- Start with `python -m solid_edge_mcp` or the `solid-edge-mcp` command (`pip install -e .`).
- Runtime data moved out of the code folder to `%LOCALAPPDATA%\SolidEdgeMCP\` (env `SE_MCP_DATA`): logs and our own
  hole settings.
- Tests: `tests/unit/` (pytest, no Solid Edge) and `tests/live/` (running Solid Edge).
- Development material (exploration spikes, API notes, history, helper scripts) moved to `../dev/`, outside the
  server.

Earlier work (phases 0-5: read tools, scratch writes, ONLINE/OFFLINE environments, synchronous multi-body modeling,
holes, planes, mirror, pattern, revolve / loft / sweep, shape builders) is logged in `dev/docs/history.md`.
