"""Live test (0.16.0): capture_view display (wireframe / hidden_lines / shaded) + hide_bodies / show_only for one
shot, everything restored afterwards (spike dev/explore/render_mode_spike.py). Online (unsaved new part, closed
without saving at the end) or offline (scratch; closed at the end).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_capture_display.py"""
from __future__ import annotations

import asyncio
import json
from contextlib import nullcontext
from pathlib import Path

from PIL import Image, ImageChops

from solid_edge_mcp import server
from solid_edge_mcp.se import document as se_doc
from solid_edge_mcp.se.part import _design_models
from solid_edge_mcp.se.session import resolve_document
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def refused(tool: str, **args) -> str:
    try:
        await call(tool, **args)
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e)


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


def P(n: str, x: float, y: float, z: float, w: float, d: float, h: float) -> dict:
    return {"name": n, "x": x, "y": y, "z": z, "width": w, "depth": d, "height": h}


async def state(doc: str) -> dict:
    def job(app):
        d = resolve_document(app, doc)
        v = d.Windows.Item(1).View
        return {"mode": v.RenderModeType, "camera": list(v.GetCamera()),
                "visible": {m.BodyName: bool(m.Body.Visible) for m in _design_models(d)},
                "sketches": [bool(p.Visible) for i in range(1, d.ProfileSets.Count + 1)
                             for p in [d.ProfileSets.Item(i).Profiles.Item(k)
                                       for k in range(1, d.ProfileSets.Item(i).Profiles.Count + 1)]]}
    return await server.worker.run(job)


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="capture_display_test")
    doc, env = r["document"], r.get("environment")
    print("part:", doc, env)
    # A small open box: two sides, bottom, top, and a shelf hidden inside.
    await call("add_panels", document=doc, panels=[
        P("SideL", 0, 0, 0, 20, 400, 600), P("SideR", 580, 0, 0, 20, 400, 600),
        P("Bottom", 20, 0, 0, 560, 400, 20), P("Top", 0, 0, 600, 600, 400, 20),
        P("Shelf", 20, 0, 290, 560, 400, 20)])
    await call("show_bodies", document=doc, bodies=["Shelf"], visible=False)   # user-hidden body
    before = await state(doc)

    shots = {}
    for disp in ("shaded", "wireframe", "hidden_lines"):
        o = await call("capture_view", document=doc, view="iso", display=disp)
        shots[disp] = Path(o["path"]).read_bytes()
        s = await state(doc)
        check(f"1 {disp}: image, display + camera restored",
              Path(o["path"]).exists() and o.get("display_restored") is True and s["mode"] == before["mode"]
              and s["camera"] == before["camera"], f"{o['path']} mode {s['mode']}")
    check("2 wireframe image differs from shaded", shots["wireframe"] != shots["shaded"])

    o = await call("capture_view", document=doc, view="iso", display="wireframe", hide_bodies=["Top", "NoSuch"])
    o2 = o
    s = await state(doc)
    check("3 hide_bodies: Top hidden in shot, unknown name reported",
          sorted(o["hidden_in_capture"]) == ["Shelf", "Top"] and o["not_found"] == ["nosuch"], json.dumps(o)[:300])
    check("4 hide_bodies: visibility restored (Shelf still hidden)",
          o["bodies_restored"] is True and s["visible"] == before["visible"], str(s["visible"]))

    o = await call("capture_view", document=doc, view="front", show_only=["Shelf", "Bottom"])
    s = await state(doc)
    check("5 show_only: only Shelf + Bottom in shot", sorted(o["hidden_in_capture"]) == ["SideL", "SideR", "Top"],
          json.dumps(o)[:300])
    check("6 show_only: visibility restored", s["visible"] == before["visible"], str(s["visible"]))

    s = await state(doc)
    check("8 sketches: visible ones hidden in wireframe shots, restored after",
          o2["sketches_hidden_in_capture"] == sum(before["sketches"]) > 0 and o2.get("sketches_restored") is True
          and s["sketches"] == before["sketches"], f"{o2.get('sketches_hidden_in_capture')} of {before['sketches']}")
    print("   wireframe shot with sketches hidden:", o2["path"])

    for label, kw, want in [("7a bad display", {"display": "xray"}, "Unknown display"),
                            ("7b both lists", {"hide_bodies": ["Top"], "show_only": ["Shelf"]}, "not both")]:
        msg = await refused("capture_view", document=doc, **kw)
        check(label + " refused", want in msg, msg[:150])

    await call("show_bodies", document=doc, bodies=["Top"], only=True)
    s = await state(doc)
    check("9 show_bodies only: just Top", [n for n, on in s["visible"].items() if on] == ["Top"], str(s["visible"]))
    await call("show_bodies", document=doc)   # show everything again
    s = await state(doc)
    check("10 show_bodies: all visible again", all(s["visible"].values()), str(s["visible"]))
    check("11 the screen is on again", await server.worker.run(lambda app: bool(app.ScreenUpdating)))

    # The bodies and sketches are switched behind a paused screen: the picture must be the one without the pause.
    pause = se_doc.screen_paused
    for kw in ({"view": "iso", "show_only": ["Shelf", "Bottom"]}, {"view": "front", "display": "wireframe", "hide_bodies": ["Top"]},
               {"view": "iso", "display": "hidden_lines", "hide_bodies": ["SideR"]}):
        pics = []
        for ctx in (pause, lambda app: nullcontext()):
            se_doc.screen_paused = ctx
            try:
                pics.append(Image.open((await call("capture_view", document=doc, **kw))["path"]).convert("L"))
            finally:
                se_doc.screen_paused = pause
        n = sum(ImageChops.difference(*pics).histogram()[9:])
        check(f"12 same picture with and without the pause: {kw}", n == 0, f"{n} pixels differ")
    if env == "offline":
        await call("close_scratch", document=doc)
    else:   # my own unsaved test part: close without saving (user rule 2026-12-08)
        await server.worker.run(lambda app: resolve_document(app, doc).Close(False))
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
