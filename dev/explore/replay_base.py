"""Replay the MODEL BASE (legs, X-rails, stretchers, glides) from logs/actions.log into another scratch part,
through the MCP tool path in-process (logged again). 2026-11-28: base into v10 (upholstery accepted by the user).
Source = the 2026-11-27 build of 20261127_220304_MODEL Lounge Chair.par, calls before the first upholstery body.
Plane ids (PL*) and profile ids (P*) are remapped in creation order.
Usage: .venv\\Scripts\\python.exe explore\\replay_base.py <target scratch .par>"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "20261127_220304_MODEL Lounge Chair.par"
STOP_AT_BODY = "SEAT CUSHION"
TOOLS = {"add_plane", "add_body", "sketch_from_points", "sketch_circle", "extrude", "mirror_body", "thin_wall",
         "revolve"}


def base_calls() -> list[dict]:
    calls = []
    for line in (ROOT / "logs" / "actions.log").read_text(encoding="utf-8").splitlines():
        if SOURCE not in line:
            continue
        rec = json.loads(line)
        if rec.get("outcome") != "ok":
            continue
        if rec["tool"] == "add_body" and rec["args"].get("name") == STOP_AT_BODY:
            break
        if rec["tool"] in TOOLS:
            calls.append(rec)
    return calls


async def call(tool: str, args: dict):
    r = await server.mcp.call_tool(tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                return c.text
    return None


async def main(target: str) -> None:
    calls = base_calls()
    print(f"{len(calls)} base calls", flush=True)
    planes: dict[str, str] = {}
    profiles: dict[str, str] = {}
    n_plane = n_prof = 0
    for rec in calls:
        tool, args = rec["tool"], dict(rec["args"])
        args["document"] = target
        if args.get("plane") in planes:
            args["plane"] = planes[args["plane"]]
        if "profile_id" in args:
            args["profile_id"] = profiles[args["profile_id"]]
        r = await call(tool, args)
        if tool == "add_plane":
            n_plane += 1
            planes[f"PL{n_plane}"] = r["plane_id"]
        if tool in ("sketch_from_points", "sketch_circle"):
            n_prof += 1
            profiles[f"P{n_prof}"] = r["profile_id"]
        brief = {k: r.get(k) for k in ("new_body", "pending_body", "plane_id", "profile_id", "check") if k in r}
        print(tool, args.get("name") or args.get("body") or "", brief, flush=True)
    await call("save_scratch", {"document": target})


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main(sys.argv[1]))
    finally:
        server.worker.stop()
