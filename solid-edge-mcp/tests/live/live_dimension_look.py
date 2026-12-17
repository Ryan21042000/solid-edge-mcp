"""Live: dimension look options (G75) + title block refresh after set_drawing_properties (G76), on a NEW unsaved
test draft of an open SAVED part (as live_drawing_edit). The draft is closed UNSAVED at the end; other open drawings
are only compared before / after.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_dimension_look.py <part name>"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from live_drawing_edit import _doc, attempt, call, check, make_draft, other_drafts, results  # noqa: F401
from solid_edge_mcp.app import worker
from solid_edge_mcp.core.util import items, safe


def raw_look(app, draft: str, dim_id: str) -> dict:
    from solid_edge_mcp.se import draft_items as I
    d = I.find_item(_doc(app, Path(draft).name).ActiveSheet, dim_id, None)
    return {"term": bool(d.TerminatorPosition), "break": int(d.BreakPosition),
            "align": bool(d.Style.ProjectionOffsetGapAlignment), "gap": round(float(d.Style.ProjectionOffsetGap), 3)}


def all_gaps(app, draft: str) -> list:
    return [round(float(d.Style.ProjectionOffsetGap), 3)
            for d in items(_doc(app, Path(draft).name).ActiveSheet.Dimensions)]


async def run_all(draft: str) -> None:
    v = await attempt("add_drawing_views", "add_drawing_views", draft=draft)
    check("views placed", bool(v), v)
    o = await attempt("add_drawing_dimensions + look", "add_drawing_dimensions", draft=draft,
                      text_position="center", arrows="inside", extension_align=True)
    dims = (o or {}).get("dimensions", {})
    check("overall dims carry the look", dims and all(
        d.get("look", {}).get("text_position") == "center" and d["look"].get("arrows") == "inside"
        and d["look"].get("extension_align") is True for d in dims.values()), dims)

    a = await attempt("add_dimension + look", "add_dimension", draft=draft, view="front", kind="distance",
                      edges=[{"side": "left", "body": BODY}, {"side": "right", "body": BODY}], offset=-25,
                      arrows="outside", text_position="end", extension_align=True, extension_gap=4)
    if a:
        r = await worker.run(lambda app: raw_look(app, draft, a["id"]))
        check("add_dimension look read back", r == {"term": True, "break": 3, "align": True, "gap": 4.0}, r)
        gaps = await worker.run(lambda app: all_gaps(app, draft))
        check("gap only on that dimension", gaps.count(4.0) == 1, gaps)
        e = await attempt("edit_dimension look", "edit_dimension", draft=draft, item=a["id"],
                          fingerprint=a["fingerprint"], arrows="inside", text_position="center", extension_gap=1.5)
        r = await worker.run(lambda app: raw_look(app, draft, a["id"]))
        check("edit_dimension look read back", e and r == {"term": False, "break": 2, "align": True, "gap": 1.5},
              {"result": e and e.get("look"), "raw": r})

    try:
        await call("add_dimension", draft=draft, view="front", kind="distance",
                   edges=[{"side": "left", "body": BODY}, {"side": "right", "body": BODY}], arrows="in")
        check("bad arrows refused", False, "not refused")
    except Exception as ex:   # noqa: BLE001
        check("bad arrows refused", "inside" in str(ex), ex)

    p = await attempt("set_drawing_properties refresh", "set_drawing_properties", draft=draft,
                      properties={"Title": "LOOK TEST"})
    check("title block refreshed", p and p.get("title_block_refreshed") is True, p)

    # deleting every view drops the model link; add_drawing_views(model=...) links the part again
    def drop_views(app):
        doc = _doc(app, Path(draft).name)
        for v in list(items(doc.ActiveSheet.DrawingViews)):
            v.Delete()
        return int(doc.ModelLinks.Count)
    links = await worker.run(drop_views, retry_busy=False)
    print("links after deleting the views:", links)
    if links == 0:
        try:
            await call("add_drawing_views", draft=draft)
            check("no link: refusal names model=", False, "not refused")
        except Exception as ex:   # noqa: BLE001
            check("no link: refusal names model=", "model=" in str(ex), ex)
    again = await attempt("relink via model=", "add_drawing_views", draft=draft, model=PART)
    check("views placed again", bool(again), again)


def area_of(app, draft: str) -> list:
    from solid_edge_mcp.se import draft as SD
    return [round(c, 1) for c in SD.sheet_area(_doc(app, Path(draft).name).ActiveSheet)]


async def main(part: str) -> None:
    global BODY, PART
    PART = part
    worker.start()
    before = await worker.run(lambda app: other_drafts(app, None))
    draft = await worker.run(lambda app: make_draft(app, part), retry_busy=False)
    print("test draft:", draft)
    try:
        info = await call("list_bodies", document=part)
        bodies = next((v for v in info.values() if isinstance(v, list) and v and isinstance(v[0], dict)), [{}])
        BODY = bodies[0].get("name")
        print("body:", BODY)
        await run_all(draft)
    finally:
        after = await worker.run(lambda app: other_drafts(app, Path(draft).name))
        check("other open drawings unchanged", after == {k: v for k, v in before.items() if k != Path(draft).name},
              {"before": before, "after": after})

        def close(app):
            d = _doc(app, Path(draft).name)
            if d.Path and "SE_MCP_Scratch" not in str(d.FullName):
                return "not closed (saved outside scratch?)"
            d.Close(False)
            return "closed unsaved"
        print("cleanup:", await worker.run(close, retry_busy=False))
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
        for n, ok, d in results:
            if not ok:
                print("  FAIL", n, d)
        worker.stop()


BODY: str | None = None
PART = ""
if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
