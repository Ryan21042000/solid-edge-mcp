"""Live: add_section_view / add_detail_view / set_view_bodies / add_component_views on the user's OPEN drawing
(user 2026-12-09: test on the open document). Everything the test adds (views, cutting planes, sheets) is deleted
at the end; the user's own views are never moved (the make-room check runs on a throwaway sheet). Never saved.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_drawing_views.py <draft name> [main sheet] [empty sheet]
Online on a saved Teamcenter drawing this calls allow_editing (the user's request to test is the permission)."""
from __future__ import annotations

import asyncio
import json
import sys

from mcp.server.mcpserver.exceptions import ToolError

from solid_edge_mcp import server  # noqa: F401  (registers the tools)
from solid_edge_mcp.app import mcp, worker
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se import draft_views as V

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    results.append((name, bool(ok), str(detail)[:400]))
    print(("PASS " if ok else "FAIL ") + name, "" if ok else detail)


async def call(tool: str, **args):
    r = await mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def refused(tool: str, match: str, **args) -> tuple[bool, str]:
    try:
        await call(tool, **args)
        return False, "not refused"
    except ToolError as e:
        return match in str(e), str(e)


def _doc(app, name):
    return next(d for d in items(app.Documents) if d.Name == name)


def snapshot(app, name) -> dict:
    doc = _doc(app, name)
    sheets = {str(s.Name): [str(v.Name) for v in items(s.DrawingViews)] for s in items(doc.Sheets)}
    cps, boxes = {}, {}
    for s in items(doc.Sheets):
        for v in items(s.DrawingViews):
            cps[str(v.Name)] = v.CuttingPlanes.Count
            boxes[str(v.Name)] = [round(x * 1000, 1) for x in v.Range()[:4]]
    return {"sheets": sheets, "cps": cps, "boxes": boxes}


def view_state(app, name, sheet, view) -> dict:
    sh, v = V.find_view(_doc(app, name), view, sheet)
    return {"name": str(v.Name), "box": [round(x * 1000, 1) for x in v.Range()[:4]], "cps": v.CuttingPlanes.Count}


def dim_values(app, name, sheet) -> list[float]:
    sh = next(s for s in _sheets(_doc(app, name)) if s.Name == sheet)
    return sorted(round(d.Value * 1000, 2) for d in items(sh.Dimensions))


def _sheets(doc) -> list:
    return [doc.Sheets.Item(i) for i in range(1, doc.Sheets.Count + 1)]


def cleanup(app, name, before) -> dict:
    """Delete every view / cutting plane / sheet that was not there before. Sheets are re-read after every
    delete: deleting a view also deletes its internal sheet, so a kept sheet list goes stale."""
    doc = _doc(app, name)
    gone = []
    for _ in range(200):   # one delete per round, re-read: deleting a section also deletes its details
        extra = next(((s, v) for s in _sheets(doc)
                      for v in [s.DrawingViews.Item(k) for k in range(1, s.DrawingViews.Count + 1)]
                      if str(v.Name) not in before["sheets"].get(str(s.Name), [])), None)
        if extra is None:
            break
        gone.append(str(extra[1].Name))
        extra[1].Delete()
    for s in _sheets(doc):
        for v in [s.DrawingViews.Item(k) for k in range(1, s.DrawingViews.Count + 1)]:
            n0 = before["cps"].get(str(v.Name))
            while n0 is not None and v.CuttingPlanes.Count > n0:
                V.delete_cutting_plane(doc, v.CuttingPlanes.Item(v.CuttingPlanes.Count))
                gone.append(f"cutting plane on {v.Name}")
    for _ in range(50):   # one sheet per round, re-read: a sheet's delete also deletes its views' internal sheets
        extra = next((s for s in _sheets(doc)
                      if safe(lambda: int(s.SectionType)) == 0 and str(s.Name) not in before["sheets"]), None)
        if extra is None:
            break
        gone.append(f"sheet {extra.Name}")
        extra.Delete()
    return {"deleted": gone, "after": snapshot(app, name)}


async def main(draft: str, main_sheet: str, empty_sheet: str) -> None:
    worker.start()
    before = await worker.run(lambda app: snapshot(app, draft))
    body_names = await worker.run(lambda app: sorted(V.body_members(
        V.find_view(_doc(app, draft), "front", main_sheet)[1])))
    print("bodies:", body_names)
    grant = await call("allow_editing", confirm="EDIT SAVED PARTS", document=draft)
    print("grant:", {k: grant.get(k) for k in ("granted", "environment")} if grant else grant)
    try:
        # --- refusals: nothing created
        ok, msg = await refused("add_section_view", "outside", draft=draft, view="front", sheet=main_sheet,
                                at=99999)
        check("section at outside the outline refused", ok, msg)
        ok, msg = await refused("set_view_bodies", "Bodies", draft=draft, view="front", sheet=main_sheet,
                                only=["NO SUCH BODY"])
        check("set_view_bodies unknown body refused", ok, msg)

        # --- section to the empty sheet, auto placement
        a = await call("add_section_view", draft=draft, view="front", sheet=main_sheet, target_sheet=empty_sheet)
        check("section A on the target sheet", a["sheet"] == empty_sheet and "SECTION" in (a["caption"] or ""), a)
        check("section A placed without moving anything", a["moved"] == [], a["moved"])
        b = await call("add_section_view", draft=draft, view="front", sheet=main_sheet, target_sheet=empty_sheet,
                       cut="horizontal", flip=True)
        check("flipped horizontal section", b["sheet"] == empty_sheet and b["looking_side"] is not None, b)
        c = await call("add_section_view", draft=draft, view="front", sheet=main_sheet, target_sheet=empty_sheet,
                       cut="horizontal")
        check("flip changes the looking side", b["looking_side"] != c["looking_side"],
              (b["looking_side"], c["looking_side"]))
        boxes = [a["box_mm"], b["box_mm"], c["box_mm"]]
        clash = any(p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3]
                    for i, p in enumerate(boxes) for q in boxes[i + 1:])
        check("sections on the target sheet don't overlap", not clash, boxes)

        # --- detail of section A, on its own sheet
        ow, oh = a["outline_mm"]
        d = await call("add_detail_view", draft=draft, view=a["view"], sheet=empty_sheet, at=[ow / 2, oh / 2],
                       radius=min(ow, oh) / 3)
        check("detail of the section", "DETAIL" in (d["caption"] or "") and d["sheet"] == empty_sheet, d)

        # --- body visibility on section A
        s = await call("set_view_bodies", draft=draft, view=a["view"], sheet=empty_sheet, only=[body_names[0]])
        check("set_view_bodies only one body", s["shown"] == [body_names[0]], s)

        # --- component page
        comp = await call("add_component_views", draft=draft, bodies=[body_names[-1]],
                          sheet_name="ZZ TEST COMPONENT", views=["top", "front"])
        check("component page added", comp["new_sheet"] == "ZZ TEST COMPONENT" and set(comp["views"]) == {"top", "front"},
              comp)
        ok, msg = await refused("add_component_views", "Bodies", draft=draft, bodies=["NO SUCH BODY"])
        check("component unknown body refused", ok, msg)
        src0 = await worker.run(lambda app: view_state(app, draft, "ZZ TEST COMPONENT", "front"))
        cs = await call("add_section_view", draft=draft, view="front", sheet="ZZ TEST COMPONENT")
        src1 = await worker.run(lambda app: view_state(app, draft, "ZZ TEST COMPONENT", "front"))
        check("same-sheet section placed beside its source", cs["sheet"] == "ZZ TEST COMPONENT", cs)
        check("same-sheet section: the source view did not move (or is reported)",
              src0["box"] == src1["box"] or any(m["view"] == src0["name"] for m in cs["moved"]), (src0, src1, cs["moved"]))

        # --- make room on a throwaway sheet full of views
        await worker.run(lambda app: V.target_sheet(_doc(app, draft), "ZZ TEST ROOM",
                                                    V.find_view(_doc(app, draft), "front", main_sheet)[0]),
                         retry_busy=False)
        full = await call("add_drawing_views", draft=draft, sheet="ZZ TEST ROOM")
        check("throwaway sheet filled", len(full["views"]) == 4, full)
        await call("add_drawing_dimensions", draft=draft, sheet="ZZ TEST ROOM")
        dims0 = await worker.run(lambda app: dim_values(app, draft, "ZZ TEST ROOM"))
        f0 = await worker.run(lambda app: view_state(app, draft, "ZZ TEST ROOM", "front"))
        ok, msg = await refused("add_section_view", "No room", draft=draft, view="front", sheet="ZZ TEST ROOM")
        f1 = await worker.run(lambda app: view_state(app, draft, "ZZ TEST ROOM", "front"))
        check("section on a full sheet refused", ok, msg)
        check("refused section left no cut line and moved nothing", f0 == f1, (f0, f1))
        try:
            r = await call("add_detail_view", draft=draft, view="front", sheet="ZZ TEST ROOM", at=[100, 100],
                           radius=60, scale="1:1")
            check("detail on a full sheet: views moved to make room", bool(r["moved"]), r)
            print("moved:", json.dumps(r["moved"])[:600])
        except ToolError as e:
            after = await call("get_draft_info", document=draft)
            room = next(s for s in after["sheets"] if s["name"] == "ZZ TEST ROOM")
            check("no room: refused, nothing placed", "No room" in str(e) and len(room["views"]) == 4, str(e))
        made_room = False
        for sc in ("1:1.5", "1:2", "1:2.5", "1:3", "1:4"):
            try:
                r = await call("add_detail_view", draft=draft, view="front", sheet="ZZ TEST ROOM", at=[100, 100],
                               radius=60, scale=sc)
            except ToolError as e:
                print(sc, "refused:", str(e)[-120:])
                continue
            print(sc, "placed", r["box_mm"], "moved:", json.dumps(r["moved"])[:500])
            made_room = made_room or bool(r["moved"])
            info = await call("get_draft_info", document=draft)
            room = next(s for s in info["sheets"] if s["name"] == "ZZ TEST ROOM")
            bx = [v["sheet_box_mm"] for v in room["views"]]
            bx = [(b["min"][0], b["min"][1], b["max"][0], b["max"][1]) for b in bx]
            clash = [(p, q) for i, p in enumerate(bx) for q in bx[i + 1:]
                     if p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3]]
            check(f"detail {sc} placed, no views overlap", not clash, clash)
        check("a detail needed the views moved / shrunk", made_room)
        dims1 = await worker.run(lambda app: dim_values(app, draft, "ZZ TEST ROOM"))
        check("dimensions keep their values when views slide / shrink", dims0 == dims1 and len(dims0) >= 2,
              (dims0, dims1))
    finally:
        out = await worker.run(lambda app: cleanup(app, draft, before), retry_busy=False)
        print("cleanup:", out["deleted"])
        diff = {k: {n: (before[k].get(n), out["after"][k].get(n)) for n in set(before[k]) | set(out["after"][k])
                    if before[k].get(n) != out["after"][k].get(n)} for k in before}
        check("cleanup: sheets and views as before", out["after"] == before, {k: v for k, v in diff.items() if v})
        worker.stop()
    n = sum(ok for _, ok, _ in results)
    print(f"\n{n}/{len(results)} passed")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "MAIN VIEWS",
                     sys.argv[3] if len(sys.argv) > 3 else "SECTION VIEWS"))
