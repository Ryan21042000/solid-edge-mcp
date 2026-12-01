"""Replay logged tool calls (actions.log) on a NEW scratch part, to reproduce failures from a design session.

The MODEL V16 session (2026-12-01, server process started 12:28:07) hit 0x80004005 in surfaces_to_solid,
cut_with_surface, extrude(through_all) and skin_surface. This replays a time window of that session in-process
(new part, same args, old profile / surface ids mapped to the new ones) and stops at a given call so variants can
be tried on the same state.

Usage (server venv):  python dev/explore/v16_replay.py <experiment>
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from solid_edge_mcp import server
from mcp.server.mcpserver.exceptions import ToolError

LOG = Path(os.environ.get("SE_MCP_DATA") or Path(os.environ["LOCALAPPDATA"]) / "SolidEdgeMCP") / "logs" / "actions.log"
PROCESS_START = "2026-12-01T12:28:07"
SKIP = {"new_part", "close_scratch", "save_scratch"}


def load() -> list[dict]:
    """The session's actions with the OLD ids each call created (P / S counters of that server process)."""
    rows, p, s = [], 0, 0
    for line in LOG.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("ts", "") < PROCESS_START:
            continue
        ok = r.get("outcome") == "ok"
        if r["tool"] == "sketch_from_points" and ok:
            p += 1
            r["old_id"] = f"P{p}"
        elif r["tool"] in ("extrude_surface", "skin_surface") and ok:
            s += 1
            r["old_id"] = f"S{s}"
        rows.append(r)
    return rows


async def call(tool: str, **args):
    t0 = time.perf_counter()
    try:
        r = await server.mcp.call_tool(tool, args)
    except ToolError as e:
        dt = time.perf_counter() - t0
        print(f"  ERR {tool} ({dt:.1f} s): {str(e)[:300]}", flush=True)
        return None
    dt = time.perf_counter() - t0
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    out = json.loads(texts[-1]) if texts else None
    return out, dt


class Replay:
    def __init__(self, doc: str):
        self.doc = doc
        self.ids: dict[str, str] = {}

    def m(self, old):
        if isinstance(old, list):
            return [self.ids.get(o, o) for o in old]
        return self.ids.get(old, old)

    async def run(self, r: dict, **override):
        args = {k: v for k, v in r["args"].items() if k != "document"}
        for k in ("profile_id", "surface"):
            if k in args:
                args[k] = self.m(args[k])
        if "surfaces" in args:
            args["surfaces"] = self.m(args["surfaces"])
        if r["tool"] == "add_round":
            bb = args.pop("within_bbox_mm", None)
            if bb:
                args["within_bbox_min_mm"], args["within_bbox_max_mm"] = bb["min"], bb["max"]
        args.update(override)
        res = await call(r["tool"], document=self.doc, **args)
        if res is None:
            return None
        out, dt = res
        new = (out or {}).get("profile_id") or (out or {}).get("surface_id")
        if r.get("old_id") and new:
            self.ids[r["old_id"]] = new
        brief = {k: out[k] for k in ("profile_id", "surface_id", "design_body", "removed_mm3", "volume_after_mm3",
                                     "surface_normal", "removed_side", "changes", "range_mm", "normal", "point_mm")
                 if isinstance(out, dict) and k in out}
        print(f"  ok  {r['tool']} {r.get('old_id', '')} ({dt:.2f} s) {json.dumps(brief)[:400]}", flush=True)
        return out


def window(rows, start: str, end: str):
    return [r for r in rows if start <= r["ts"][11:19] <= end and r["tool"] not in SKIP]


async def new_doc(name: str) -> str:
    out, _ = await call("new_part", template=r"Company\CompanyPart.par", name=name)
    print("part:", out["document"], out.get("environment"), flush=True)
    return out["document"]


async def main(exp: str) -> None:
    rows = load()
    if exp == "intersect4":          # issue 1: 3 tubes + skin, intersect (logged: 50 s, E_FAIL)
        rp = Replay(await new_doc("v16 intersect4"))
        for r in window(rows, "12:31:41", "12:32:33"):
            await rp.run(r)
    elif exp == "intersect3":        # the same 3 tubes only (logged ok): what solid comes out?
        rp = Replay(await new_doc("v16 intersect3"))
        for r in window(rows, "12:33:16", "12:33:19"):
            await rp.run(r)
    elif exp == "fronttube":         # issue 3: part 2 up to the failing front-tube cut
        rp = Replay(await new_doc("v16 fronttube"))
        for r in window(rows, "12:33:16", "12:34:15"):
            await rp.run(r)
    elif exp == "throughall":        # issue 4: part 2 state, then the offset-front-plane through-all cut
        rp = Replay(await new_doc("v16 throughall"))
        for r in window(rows, "12:33:16", "12:34:05"):
            await rp.run(r)
        for r in window(rows, "12:34:48", "12:34:53"):
            await rp.run(r)
    elif exp == "skinafter":         # issue 2: part 3 (body first, then the skin)
        rp = Replay(await new_doc("v16 skinafter"))
        for r in window(rows, "12:35:31", "12:35:33"):
            await rp.run(r)
    else:
        raise SystemExit(f"unknown experiment {exp}")
    print("ids:", rp.ids)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main(sys.argv[1]))
    finally:
        server.worker.stop()
