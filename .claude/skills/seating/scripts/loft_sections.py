"""Loft ONE upholstery body through a sections JSON (from sections_kit.save) via the solid-edge MCP server code,
run IN-PROCESS (same safety guards; every call logged to logs/actions.log). Use this instead of passing 30-40
sections x 72 points through MCP tool calls one by one (~70k tokens per body).
Run with the SERVER venv:
  "c:\\RYAN\\SE MCP\\solid-edge-mcp\\.venv\\Scripts\\python.exe" loft_sections.py --sections f.json --key seat
      --body "SEAT CUSHION" (--doc <open scratch part> | --new "<part name>" [--template Company\\CompanyPart.par])
      [--into] [--split N | --split none] [--diagnose]
 --into      add to the EXISTING body --body (else add_body first)
 --split     split index for every section (default: each section's "split", else half the points);
             "none" = single closed splines (fine for convex cushion sections, folds on deep U sections)
 --diagnose  if the loft fails: loft every neighbouring PAIR into fresh bodies of a NEW scratch part, report the
             failing pairs, close that part. (A failed loft spends the pending body; this script re-adds it.)
 --tip F     two-stage loft for very thin closures (pillow_end past f ~0.995 fails as ONE loft although every
             pair lofts): main loft through the sections with f <= F (and all base sections), then each end's
             sections with f >= F lofted INTO the body (one loft per end, pairs as fallback).
Prints JSON: document, ok, volume_mm3, seconds, failing pairs."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                return c.text
    return None


def split_of(sec: dict, mode):
    if mode == "none":
        return None
    if mode is not None:
        return [int(mode)]
    if isinstance(sec.get("split"), list):          # several anchors (sections_kit.points_anchored)
        return [int(i) for i in sec["split"]]
    return [int(sec.get("split") or len(sec["points_mm"]) // 2)]


async def loft(doc: str, secs: list, body: str, into: bool, split) -> tuple[bool, object]:
    if not into:
        await call("add_body", document=doc, name=body)
    ids = []
    for s in secs:
        r = await call("sketch_from_points", document=doc, plane=s["plane"], points_mm=s["points_mm"],
                       offset_mm=s["offset_mm"], smooth=True, split_at=split_of(s, split))
        ids.append(r["profile_id"])
    try:
        r = await call("loft", document=doc, profile_ids=ids, body=body if into else None)
        vol = next((b["volume_mm3"] for b in r["bodies"] if b["name"] == body), None)
        return True, vol
    except ToolError as e:
        return False, str(e)[:200]


async def diagnose(secs: list, split, template: str) -> list:
    diag = (await call("new_part", template=template, name="loft_diagnose"))["document"]
    bad = []
    for i, (a, b) in enumerate(zip(secs, secs[1:])):
        ok, _ = await loft(diag, [a, b], f"PAIR {i}", False, split)
        if not ok:
            bad.append([i, a["c"], b["c"]])
    await call("close_scratch", document=diag)
    return bad


async def tips(doc: str, secs: list, f_split: float, body: str, split) -> dict:
    """Loft each end's closing sections (f >= f_split) into the body: one loft per end, pairs as fallback."""
    idx = [i for i, s in enumerate(secs) if s.get("f", 0.0) >= f_split - 1e-9]
    left = [secs[i] for i in idx if i < len(secs) // 2]          # loft order: tip ... f_split
    right = [secs[i] for i in idx if i >= len(secs) // 2]        # f_split ... tip
    res = {}
    for side, run in (("left", left), ("right", right)):
        if len(run) < 2:
            continue
        ok, vol = await loft(doc, run, body, True, split)
        if ok:
            res[side] = {"one_loft": True, "volume_mm3": vol}
            continue
        bad = 0
        for a, b in zip(run, run[1:]):
            okp, vol = await loft(doc, [a, b], body, True, split)
            bad += not okp
        res[side] = {"one_loft": False, "failed_pairs": bad, "volume_mm3": vol}
    return res


async def main(a) -> None:
    secs = json.loads(Path(a.sections).read_text())[a.key]
    doc = a.doc or (await call("new_part", template=a.template, name=a.new))["document"]
    t0 = time.time()
    main_secs = secs if a.tip is None else [s for s in secs if s.get("f", 0.0) <= a.tip + 1e-9]
    ok, res = await loft(doc, main_secs, a.body, a.into, a.split)
    out = {"document": doc, "body": a.body, "sections": len(main_secs), "ok": ok}
    out["volume_mm3" if ok else "error"] = res
    if ok and a.tip is not None:
        out["tips"] = await tips(doc, secs, a.tip, a.body, a.split)
    out["seconds"] = round(time.time() - t0, 1)
    if not ok and a.diagnose:
        out["failing_pairs"] = await diagnose(secs, a.split, a.template)
    await call("save_scratch", document=doc)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sections", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--body", required=True)
    p.add_argument("--doc")
    p.add_argument("--new")
    p.add_argument("--template", default=r"Company\CompanyPart.par")
    p.add_argument("--into", action="store_true")
    p.add_argument("--split")
    p.add_argument("--diagnose", action="store_true")
    p.add_argument("--tip", type=float)
    args = p.parse_args()
    if not (args.doc or args.new):
        p.error("give --doc (an open scratch part) or --new (name of a new part)")
    server.worker.start()
    try:
        asyncio.run(main(args))
    finally:
        server.worker.stop()
