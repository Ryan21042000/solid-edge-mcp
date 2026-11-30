"""Spike 14 (2026-11-28, NEW scratch part, through the MCP tool path in-process = logged; no camera changes):
MODEL front v7 = combine methods.
 1 SHELL  ONE loft through front_v4.json shell_v4 (nose v4: rim descends like the STEP, round tip, tiny last cap)
          + the smooth main sections; 2 pieces per section split at the deck centre (index 36).
          Fallbacks: main loft + nose loft into SHELL; then nose in pairs.
 2 SEAT   lofted SIDE TO SIDE through front_v3.json seat_x (x = const side profiles, bullnose in every section;
          end caps on the hidden sides inside the arms), split at the back-most point (index 36).
 3 BACK   same through back_x (rounded top in every section).
 4 ROUND  the small hidden side caps of both cushions (loft + round), dry run first, R 6 -> 3 -> 1.5 mm.
Usage: .venv\\Scripts\\python.exe explore\\spline_loft_spike14.py"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
SP = Path(__file__).resolve().parent / "step_sections"
IN = 25.4
log: dict = {}


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                return c.text
    return None


def vol_of(r: dict, name: str):
    return next((b["volume_mm3"] for b in r.get("bodies", []) if b["name"] == name), None)


async def sections(doc, secs, split=(36,)):
    ids = []
    for s in secs:
        r = await call("sketch_from_points", document=doc, plane=s["plane"], points_mm=s["points_mm"],
                       offset_mm=s["offset_mm"], smooth=True, split_at=list(split) if split else None)
        ids.append(r["profile_id"])
    return ids


async def try_loft(doc, secs, body=None, split=(36,)):
    t0 = time.time()
    try:
        r = await call("loft", document=doc, profile_ids=await sections(doc, secs, split), body=body)
        return True, r, round(time.time() - t0, 1)
    except ToolError as e:
        return False, str(e)[:160], round(time.time() - t0, 1)


async def cushion(doc, name, secs, label):
    await call("add_body", document=doc, name=name)
    ok, r, t = await try_loft(doc, secs)
    log[f"{label}_side_to_side"] = {"ok": ok, "s": t, "volume_mm3": vol_of(r, name) if ok else r}
    if ok:
        return True
    # fallback A: closed single splines (no split)
    ok, r, t = await try_loft(doc, secs, split=None)
    log[f"{label}_closed_splines"] = {"ok": ok, "s": t, "volume_mm3": vol_of(r, name) if ok else r}
    if ok:
        return True
    # fallback B: leave out the seam-groove sections (x = 0, +-5)
    keep = [s for s in secs if all(abs(s["c"] - g) > 1e-6 for g in (0.0, 5.0, -5.0))]
    ok, r, t = await try_loft(doc, keep)
    log[f"{label}_no_groove_sections"] = {"ok": ok, "s": t, "n": len(keep), "volume_mm3": vol_of(r, name) if ok else r}
    return ok


async def round_caps(doc, name, x_end_mm, z_lo, z_hi):
    res = {}
    for sign in (-1, 1):
        x = sign * x_end_mm
        box = dict(within_bbox_min_mm=[x - 1.0, -500, z_lo], within_bbox_max_mm=[x + 1.0, 500, z_hi])
        dry = await call("add_round", document=doc, body=name, radius_mm=6, dry_run=True, **box)
        n = dry.get("count", dry.get("edge_count", len(dry.get("edges", []))))
        side = {"edges": n}
        if n:
            for r_mm in (6.0, 3.0, 1.5):
                try:
                    out = await call("add_round", document=doc, body=name, radius_mm=r_mm, dry_run=False, **box)
                    side[f"R{r_mm}"] = {"ok": True, "changes": out.get("changes")}
                    break
                except ToolError as e:
                    side[f"R{r_mm}"] = {"ok": False, "error": str(e)[:120]}
        res["left" if sign < 0 else "right"] = side
    return res


async def main() -> None:
    v4 = json.loads((SP / "front_v4.json").read_text())
    v3 = json.loads((SP / "front_v3.json").read_text())
    doc = (await call("new_part", template=Company, name="smooth_chair_v7"))["document"]
    log["doc"] = doc

    # 1 SHELL
    shell = v4["shell_v4"]
    await call("add_body", document=doc, name="SHELL")
    ok, r, t = await try_loft(doc, shell)
    log["shell_one_loft"] = {"ok": ok, "s": t, "n": len(shell), "volume_mm3": vol_of(r, "SHELL") if ok else r}
    if not ok:
        main_secs = [s for s in shell if s["c"] >= -12.0 - 1e-9]
        nose = [s for s in shell if s["c"] <= -12.0 + 1e-9]
        ok1, r1, _ = await try_loft(doc, main_secs)
        log["shell_main"] = {"ok": ok1, "volume_mm3": vol_of(r1, "SHELL") if ok1 else r1}
        if ok1:
            ok2, r2, _ = await try_loft(doc, nose, body="SHELL")
            log["shell_nose_one_loft"] = {"ok": ok2, "volume_mm3": vol_of(r2, "SHELL") if ok2 else r2}
            if not ok2:
                fails = 0
                for s0, s1 in zip(nose, nose[1:]):
                    okp, rp, _ = await try_loft(doc, [s0, s1], body="SHELL")
                    fails += not okp
                log["shell_nose_pairs"] = {"failed_pairs": fails, "of": len(nose) - 1}

    # 2 SEAT, 3 BACK: side to side
    seat_ok = await cushion(doc, "SEAT CUSHION", v3["seat_x"], "seat")
    back_ok = await cushion(doc, "BACK CUSHION", v3["back_x"], "back")
    await call("save_scratch", document=doc)

    # 4 ROUND the hidden side caps
    if seat_ok:
        s0 = v3["seat_x"][0]
        zs = [p[1] for p in s0["points_mm"]]
        log["seat_cap_rounds"] = await round_caps(doc, "SEAT CUSHION", abs(s0["offset_mm"]), min(zs) - 5, max(zs) + 5)
    if back_ok:
        b0 = v3["back_x"][0]
        zs = [p[1] for p in b0["points_mm"]]
        log["back_cap_rounds"] = await round_caps(doc, "BACK CUSHION", abs(b0["offset_mm"]), min(zs) - 5, max(zs) + 5)
    await call("save_scratch", document=doc)
    print(json.dumps(log, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
