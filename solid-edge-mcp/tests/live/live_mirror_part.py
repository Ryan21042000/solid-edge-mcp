"""Live test: an opposite-handed unit, the user's sequence (video 2026-12-22). mirror_part into a new unsaved part, then in an
own unsaved draft: the source on sheet 1, a second sheet with the opposite part + its label block. Everything made here
is closed unsaved; the source and the opposite part are only read. ONLINE. Refuses to start while any open document has
unsaved changes: Solid Edge crashed in this test on 2026-12-22 (G79).
Usage: live_mirror_part.py <open source part> [<open, saved opposite part>] [--allow-dirty]"""
import asyncio
import json
import sys
from pathlib import Path

from solid_edge_mcp import server
from solid_edge_mcp.app import worker
from solid_edge_mcp.core.util import items, safe

TPL = json.loads((Path(__file__).parent / "local_templates.json").read_text(encoding="utf-8"))
ALLOW_DIRTY = "--allow-dirty" in sys.argv      # only after the user's OK
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
fails = 0


def check(name, ok, info=""):
    global fails
    fails += not ok
    print(("PASS " if ok else "FAIL ") + name, info)


async def call(tool, **a):
    r = await server.mcp.call_tool(tool, a)
    return json.loads([c.text for c in r.content if getattr(c, "type", "") == "text"][-1])


def state(app):
    return {str(d.Name): bool(safe(lambda: d.Dirty)) for d in items(app.Documents)}


def close(app, name):
    d = next((d for d in items(app.Documents) if str(d.Name) == name), None)
    if d is not None and not d.Path:      # only a never-saved document made here
        d.Close(False)


def activate(app, name):
    d = next((d for d in items(app.Documents) if str(d.Name) == name), None)
    if d is not None:
        d.Activate()


async def main(source, opposite):
    before = await worker.run(state)
    if any(before.values()) and not ALLOW_DIRTY:
        raise SystemExit(f"Unsaved changes in {[n for n, d in before.items() if d]}: save them first.")
    active = await worker.run(lambda app: str(app.ActiveDocument.Name))
    made = []
    try:
        for ordered in (True, False):
            r = await call("mirror_part", source=source, template=TPL["tc_part"], ordered=ordered)
            made.append(r["document"])
            check(f"mirror_part ordered={ordered}", r["check"] == "ok" and r["modeling_mode"] == ("ordered" if ordered else "synchronous"),
                  {k: r.get(k) for k in ("document", "matched", "renamed", "modeling_mode", "elapsed_s", "missing")})
        if opposite:
            def new_draft(app):
                from solid_edge_mcp.core import safety
                from solid_edge_mcp.core import environment  # noqa: F401
                from solid_edge_mcp.se import templates
                d = app.Documents.Add("SolidEdge.DraftDocument", str(templates.resolve_template(TPL["tc_draft"], teamcenter=True)))
                safety.register_tc_new_doc(d)
                return str(d.Name), str(d.ActiveSheet.Name)
            dft, first = await worker.run(new_draft, retry_busy=False)
            made.append(dft)
            a = await call("add_drawing_view", draft=dft, orientation="dimetric", scale="1:8", model=source, sheet=first)
            s = await call("edit_sheets", draft=dft, action="add", name="LEFT UNIT")
            s = await call("edit_sheets", draft=dft, action="move", name="LEFT UNIT", number=2)
            check("sheet second", [x["name"] if isinstance(x, dict) else x for x in s["sheets"]][1] == "LEFT UNIT", s["sheets"])
            v = await call("add_drawing_view", draft=dft, orientation="dimetric", scale="1:8", model=opposite, sheet="LEFT UNIT",
                           place_mm=[190, 134])
            check("view of the opposite part", abs((v["box_mm"][0] + v["box_mm"][2]) / 2 - 190) < 1, {k: v[k] for k in v if k in ("view", "name", "scale", "box_mm", "model")})
            await call("edit_drawing_view", draft=dft, view=v["view"], shading="gray")
            info = await call("get_draft_info", document=dft, sheet="LEFT UNIT")
            view = info["sheets"][0]["views"][0]
            check("two models linked", len(info["model_links"]) == 2 and view["model"].lower().endswith(opposite.lower()))
            check("same scale", view["scale"] == "1:8", view["sheet_box_mm"])
            names = await call("place_block", draft=dft)
            print("label blocks:", [n for n in json.dumps(names).split('"') if "UNIT" in n])
            b = await call("place_block", draft=dft, block="__LEFT UNIT", sheet="LEFT UNIT", place_mm=[178, 52], scale=1.25)
            print("block:", json.dumps(b)[:700])
            p = await call("capture_drawing", draft=dft, sheet="LEFT UNIT")
            check("picture shows the sheet", "warning" not in p, p["path"])
    finally:
        for n in reversed(made):
            await worker.run(lambda app, n=n: close(app, n), retry_busy=False)
        await worker.run(lambda app: activate(app, active))
    after = await worker.run(state)
    check("other documents unchanged", after == before, after)
    print("ALL PASS" if not fails else f"{fails} FAILED")


worker.start()
try:
    asyncio.run(asyncio.wait_for(main(ARGS[0], ARGS[1] if len(ARGS) > 1 else None), 100))
finally:
    worker.stop()
