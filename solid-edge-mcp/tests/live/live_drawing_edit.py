"""Live: drawing edit tools (round 3) on a NEW unsaved test draft of an open SAVED part. The draft is made from the
draft template (as new_drawing does; works when the part already has a drawing), every new tool runs once with a
read-back check, and the draft is closed UNSAVED at the end. Other open drawings are only compared before / after.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_drawing_edit.py <part name> [--library <block library .dft>]
Template: tests/live/local_templates.json key "tc_draft" (online) / "local_draft" (offline)."""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from solid_edge_mcp import server  # noqa: F401  (registers the tools)
from solid_edge_mcp.app import mcp, worker
from solid_edge_mcp.core import environment
from solid_edge_mcp.core.safety import register_tc_new_doc
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se import draft_edges as E
from solid_edge_mcp.se import draft_views as V
from solid_edge_mcp.se import templates
from solid_edge_mcp.se.session import DRAFT_TYPES

results: list[tuple[str, bool, str]] = []
TEMPLATES = json.loads((Path(__file__).parent / "local_templates.json").read_text(encoding="utf-8"))


def check(name: str, ok: bool, detail: object = "") -> None:
    results.append((name, bool(ok), str(detail)[:500]))
    print(("PASS " if ok else "FAIL ") + name, "" if ok else detail)


async def call(tool: str, **args):
    r = await mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def attempt(label: str, tool: str, **args):
    """Call a tool; a refusal / error is a FAIL for `label` (returns None) so the run goes on."""
    try:
        return await call(tool, **args)
    except ToolError as e:
        check(label, False, f"{tool} raised: {e}")
        return None


async def refused(tool: str, match: str, **args) -> tuple[bool, str]:
    try:
        await call(tool, **args)
        return False, "not refused"
    except ToolError as e:
        return match.lower() in str(e).lower(), str(e)


def _doc(app, name):
    return next(d for d in items(app.Documents) if str(d.Name) == name)


def other_drafts(app, mine: str | None) -> dict:
    """Fingerprint of every OTHER open drawing: views + boxes, item counts per working sheet."""
    out = {}
    for d in items(app.Documents):
        if safe(lambda: int(d.Type)) not in DRAFT_TYPES or str(d.Name) == mine:
            continue
        snap = {}
        for s in items(d.Sheets):
            if safe(lambda: int(s.SectionType)) != 0:
                continue
            snap[str(s.Name)] = {
                "views": {str(v.Name): [round(x * 1000, 1) for x in v.Range()[:4]] for v in items(s.DrawingViews)},
                "counts": [safe(lambda: getattr(s, c).Count) for c in
                           ("Dimensions", "TextBoxes", "Balloons", "Leaders", "BlockOccurrences", "Lines2d")]}
        out[str(d.Name)] = snap
    return out


def make_draft(app, part_name: str) -> str:
    env = environment.current(app)
    tc = env == environment.ONLINE
    key = "tc_draft" if tc else "local_draft"
    tpath = templates.resolve_template(TEMPLATES[key], teamcenter=tc)
    part = _doc(app, part_name)
    doc = app.Documents.Add("SolidEdge.DraftDocument", str(tpath))
    if tc:
        register_tc_new_doc(doc)
    else:
        from solid_edge_mcp.core.safety import quiet_alerts, unique_scratch_path
        with quiet_alerts(app):
            doc.SaveAs(str(unique_scratch_path("", "drawing_edit_test", ".dft")))
    doc.ModelLinks.Add(part.FullName)
    return str(doc.Name) if tc else str(doc.FullName)


def edge_facts(app, draft: str, view: str) -> dict:
    """Bodies with straight sides, and whether the view shows circles / arcs."""
    sh, v = V.find_view(_doc(app, Path(draft).name), view)
    found = [e for e, _ in E.list_edges(v)]
    rounds = []
    for i, e in enumerate(found):
        if e["kind"] not in ("circle", "arc"):
            continue
        cx, cy = e["center_mm"]
        r = e["radius_mm"]
        for p in ((cx, cy + r), (cx + r, cy), (cx - r, cy), (cx, cy - r)):   # a point ON it that picks only it
            try:
                if E.choose_edge(found, {"at": list(p)}, (0.0, 0.0), 1.0) == i:
                    rounds.append((e["body"], e["kind"], [round(c, 3) for c in p], round(r, 3)))
                    break
            except ValueError:
                pass
        if len(rounds) == 3:
            break
    return {"sides": E.side_edges(found), "round": rounds}


def doc_facts(app, draft: str) -> dict:
    doc = _doc(app, Path(draft).name)
    blocks = [str(b.Name) for b in items(doc.Blocks)]
    fills = [str(safe(lambda: f.Name)) for f in items(doc.FillStyles)] if safe(lambda: doc.FillStyles) else []
    dstyles = [str(safe(lambda: s.Name)) for s in items(doc.DimensionStyles)]
    return {"blocks": blocks, "fills": fills, "dim_styles": dstyles, "tables": safe(lambda: doc.Tables.Count, 0)}


def count(app, draft: str, coll: str) -> int:
    return int(getattr(_doc(app, Path(draft).name).ActiveSheet, coll).Count)


async def main(part: str, library: str | None) -> None:
    worker.start()
    before_others = await worker.run(lambda app: other_drafts(app, None))
    draft = await worker.run(lambda app: make_draft(app, part), retry_busy=False)
    print("test draft:", draft)
    try:
        await run_all(part, draft, library)
    finally:
        after_others = await worker.run(lambda app: other_drafts(app, Path(draft).name))
        check("other open drawings unchanged", after_others == {k: v for k, v in before_others.items()
                                                                  if k != Path(draft).name},
              {"before": before_others, "after": after_others})

        def close(app):
            d = _doc(app, Path(draft).name)
            if d.Path and "SE_MCP_Scratch" not in str(d.FullName):
                return "not closed (saved outside scratch?)"
            d.Close(False)
            return "closed unsaved"
        print("cleanup:", await worker.run(close, retry_busy=False))
        passed = sum(ok for _, ok, _ in results)
        print(f"\n{passed}/{len(results)} passed")
        for n, ok, d in results:
            if not ok:
                print("  FAIL", n, d)
        worker.stop()


async def run_all(part: str, draft: str, library: str | None) -> None:
    views = await call("add_drawing_views", draft=draft)
    check("setup: 4 views", set(views.get("views", {})) == {"top", "front", "right", "dimetric"}, views)
    sheet = views["sheet"]

    # ---- get_draft_info include ----
    info = await call("get_draft_info", document=draft,
                      include=["dimensions", "annotations", "blocks", "tables", "sheets", "edges"])
    si = info.get("sheet_items", [])
    check("include: per-sheet items + edges", si and "edges" in si[0] and "items" in si[0], info.keys())
    check("include: sheet list + tables", "sheet_list" in info and "tables" in info, info.keys())
    r = await refused("get_draft_info", "allowed", document=draft, include=["views"])
    check("include: unknown word refused", *r)
    facts = await worker.run(lambda app: edge_facts(app, draft, "front"))
    print("front sides:", facts)
    body = next((b for b, s in facts["sides"].items() if set(s) == {"bottom", "left", "right", "top"}), None)
    check("a body with 4 sides on the front", body is not None, facts)
    if body is None:
        return
    dfacts = await worker.run(lambda app: doc_facts(app, draft))
    print("draft facts:", {k: (v[:8] if isinstance(v, list) else v) for k, v in dfacts.items()})

    # ---- views ----
    nviews = lambda: worker.run(lambda app: sum(int(s.DrawingViews.Count) for s in V._working(  # noqa: E731
        _doc(app, Path(draft).name))))
    n0 = await nviews()
    out = await attempt("add_drawing_view part", "add_drawing_view", draft=draft, kind="part",
                        orientation="back")
    if out:
        check("add_drawing_view part: one more view", await nviews() == n0 + 1, out)
        v = out["view"]
        e = await attempt("edit_drawing_view", "edit_drawing_view", draft=draft, view=v, shading="gray",
                          caption="TEST VIEW", show_caption=True, lock=True)
        if e:
            ch = e.get("changed", {})
            check("edit_drawing_view: shading / caption / lock", ch.get("shading") == "gray"
                  and ch.get("caption") == "TEST VIEW" and ch.get("lock") is True, e)
        r = await refused("edit_drawing_view", "delete", draft=draft, view=v, delete=True, scale="1:4")
        check("edit_drawing_view: delete + change refused", *r)
        d = await attempt("edit_drawing_view delete", "edit_drawing_view", draft=draft, view=v, delete=True)
        check("edit_drawing_view delete: view gone", d and await nviews() == n0, d)
    out = await attempt("auxiliary view", "add_drawing_view", draft=draft, kind="auxiliary", view="front",
                        edge={"body": body, "side": "top"})
    if out:
        check("auxiliary view added", await nviews() == n0 + 1, out)
        await call("edit_drawing_view", draft=draft, view=out["view"], delete=True)
    w, h = views["model_size_mm"][0], views["model_size_mm"][2]
    out = await attempt("detail_rect", "add_drawing_view", draft=draft, kind="detail_rect", view="front",
                        rect=[0, 0, w / 4, h / 4])
    if out:
        check("detail_rect added", await nviews() == n0 + 1, out)
        await call("edit_drawing_view", draft=draft, view=out["view"], delete=True)
    check("views back to the start", await nviews() == n0, await nviews())

    made: list[str] = []
    # ---- dimensions ----
    dims0 = await worker.run(lambda app: count(app, draft, "Dimensions"))
    dist = await attempt("add_dimension distance", "add_dimension", draft=draft, view="front", kind="distance",
                         edges=[{"body": body, "side": "left"}, {"body": body, "side": "right"}], offset=8)
    length = await attempt("add_dimension length", "add_dimension", draft=draft, view="front", kind="length",
                           edges=[{"body": body, "side": "top"}], offset=16)
    if dist and length:
        made += [dist["id"], length["id"]]
        check("distance left-right = length of the top edge", abs(dist["value"] - length["value"]) < 0.1,
              (dist, length))
        check("distance placed outside the view", dist.get("placed_outside_view") is True, dist)
    ang = await attempt("add_dimension angle", "add_dimension", draft=draft, view="front", kind="angle",
                        edges=[{"body": body, "side": "left"}, {"body": body, "side": "top"}])
    if ang:
        made.append(ang["id"])
        check("angle: inner angle 90", abs(ang.get("inner_angle_deg", 0) - 90) < 0.01, ang)
    if facts["round"]:
        b, kind, ctr, rad = facts["round"][0]
        for k in ("radius", "diameter"):
            rd = await attempt(f"add_dimension {k} on a view {kind}", "add_dimension", draft=draft, view="front",
                               kind=k, edges=[{"at": ctr}])
            if rd:
                made.append(rd["id"])
                want = rad if k == "radius" else 2 * rad
                check(f"{k} on a view {kind} = {want:.2f}", abs(rd.get("value", 0) - want) < 0.05, rd)
    else:
        print("SKIP radius / diameter: the front view shows no circles / arcs")
    if dist:
        e = await attempt("edit_dimension", "edit_dimension", draft=draft, item=dist["id"], prefix="(2X) ",
                          text_scale=1.5, fingerprint=dist["fingerprint"])
        if e:
            check("edit_dimension prefix + text scale", e.get("prefix") == "(2X) "
                  and abs((e.get("text_scale") or 0) - 1.5) < 1e-6, e)
        r = await refused("edit_dimension", "delete and add again", draft=draft, item=dist["id"], style="X")
        check("edit_dimension style refused", *r)
        r = await refused("edit_dimension", "re-read", draft=draft, item=dist["id"], prefix="x",
                          fingerprint="00000000")
        check("edit_dimension stale fingerprint refused", *r)
    n = await worker.run(lambda app: count(app, draft, "Dimensions"))
    r = await refused("add_dimension", "", draft=draft, view="front", kind="distance", text_scale="big",
                      edges=[{"body": body, "side": "left"}, {"body": body, "side": "right"}])
    check("R4: failed add_dimension leaves nothing", r[0] and await worker.run(
        lambda app: count(app, draft, "Dimensions")) == n, r)
    check("dimension count = start + made", n == dims0 + len([m for m in made if m.startswith("dimension")]),
          (dims0, n, made))

    # ---- annotations / center lines ----
    t = await attempt("add_annotation text", "add_annotation", draft=draft, kind="text", text="TEST NOTE\nLINE 2",
                      place_mm=[60, 40], text_scale=1.2)
    if t:
        made.append(t["id"])
        check("text read back (2 lines)", "LINE 2" in (t.get("text") or ""), t)
    for kind, txt in (("callout", "TEST CALLOUT"), ("balloon", "1"), ("leader", None)):
        a = await attempt(f"add_annotation {kind}", "add_annotation", draft=draft, kind=kind, text=txt,
                          view="front", edge={"body": body, "side": "top"})
        if a:
            made.append(a["id"])
            check(f"{kind} id kind", a["id"].startswith(kind + ":"), a)
    c = await attempt("add_center_lines between", "add_center_lines", draft=draft, view="front",
                      between=[{"body": body, "side": "left"}, {"body": body, "side": "right"}])
    if c:
        made += [x["id"] for x in c["created"]]
        check("center line made", len(c["created"]) == 1, c)
    c = await attempt("add_center_lines at", "add_center_lines", draft=draft, view="front", at=[10, 10])
    if c:
        made += [x["id"] for x in c["created"]]
        check("center mark made", len(c["created"]) == 1, c)

    # ---- 2D + blocks ----
    fill = {"style": dfacts["fills"][0], "at": [255, 25]} if dfacts["fills"] else None
    g = await attempt("draw_2d", "draw_2d", draft=draft, fill=fill, shapes=[
        {"type": "rect", "points": [[250, 20], [270, 30]], "style": "Phantom"},
        {"type": "circle", "center": [290, 25], "radius": 5}])
    if g:
        made += [x["id"] for x in g["created"]]
        check("draw_2d: 4 lines + circle (+ fill)", len(g["created"]) == 5 + (1 if fill else 0), g)
        if fill:
            check("fill area 200 mm2", abs((g.get("fill") or {}).get("area_mm2", 0) - 200) < 1, g.get("fill"))
    gv = await attempt("draw_2d in a view", "draw_2d", draft=draft, view="front",
                       shapes=[{"type": "line", "points": [[0, 0], [50, 50]]}])
    blocks = [b for b in dfacts["blocks"] if not b.isdigit()]
    if blocks:
        b = await attempt("place_block on sheet", "place_block", draft=draft, block=blocks[0], place_mm=[300, 60],
                          scale=0.2)
        if b:
            made.append(b["id"])
            check("block placed", b["id"].startswith("block:"), b)
        bv = await attempt("place_block in view", "place_block", draft=draft, block=blocks[0], view="front",
                           at=[10, 10], scale=0.2)
    else:
        bv = None
        print("SKIP place_block: the draft has no blocks")
    r = await refused("place_block", "no block", draft=draft, block="NO SUCH BLOCK", place_mm=[1, 1])
    check("place_block unknown name refused", *r)
    if library:
        mt = os.path.getmtime(library)
        lb = await attempt("place_block from library", "place_block", draft=draft, block=os.environ.get("SE_MCP_TEST_LIBRARY_BLOCK", ""),
                           library=library, place_mm=[300, 90])
        check("library file unchanged", os.path.getmtime(library) == mt, library)
    in_view = [x["id"] for x in ((gv or {}).get("created", []))] + ([bv["id"]] if bv else [])
    if in_view:
        inf = await call("get_draft_info", document=draft, include=["blocks"])
        listed = {x["id"] for si_ in inf["sheet_items"] for items_ in si_.get("view_items", {}).values()
                  for x in items_}
        check("in-view items listed under view_items", set(in_view) <= listed, (in_view, listed))

    # ---- move / delete ----
    if t:
        mv = await attempt("move_drawing_items text", "move_drawing_items", draft=draft, items=[t["id"]], dx=10,
                           dy=5)
        if mv:
            check("text moved 10 / 5", [m["id"] for m in mv["moved"]] == [t["id"]], mv)
    if dist:
        mv = await attempt("move_drawing_items dimension", "move_drawing_items", draft=draft, items=[dist["id"]],
                           dx=0, dy=5)
        if mv:
            check("dimension moved 5 up", [m["id"] for m in mv["moved"]] == [dist["id"]], mv)
    r = await refused("delete_drawing_items", "dimension:999999", draft=draft, items=made + ["dimension:999999"])
    check("delete with a missing id deletes nothing", r[0], r)
    if in_view:
        d = await attempt("delete in-view items", "delete_drawing_items", draft=draft, items=in_view, view="front")
        check("in-view items deleted", d and len(d["deleted"]) == len(in_view), d)
    pre = await call("get_draft_info", document=draft, include=["dimensions", "annotations", "blocks"])
    have = {x["id"] for si_ in pre["sheet_items"] if si_["sheet"] == sheet for x in si_["items"]}
    check("every made id still listed before the delete", set(made) <= have, sorted(set(made) - have))
    d = await attempt("delete_drawing_items", "delete_drawing_items", draft=draft, items=made)
    if d:
        check("all made items deleted", sorted(d["deleted"]) == sorted(made), d)
        info = await call("get_draft_info", document=draft, include=["dimensions", "annotations", "blocks"])
        left = [x["id"] for s in info["sheet_items"] if s["sheet"] == sheet for x in s["items"]]
        check("sheet has none of them left", not set(left) & set(made), left)

    # ---- sheets / tables / properties / picture ----
    s = await attempt("edit_sheets add", "edit_sheets", draft=draft, action="add", name="TEST SHEET")
    if s:
        check("sheet added at the end", s["sheets"][-1] == "TEST SHEET", s)
        s = await attempt("edit_sheets rename", "edit_sheets", draft=draft, action="rename", name="TEST SHEET",
                          new_name="TEST SHEET 2")
        s = await attempt("edit_sheets move", "edit_sheets", draft=draft, action="move", name="TEST SHEET 2",
                          number=1)
        if s:
            check("sheet moved first", s["sheets"][0] == "TEST SHEET 2", s)
        await attempt("edit_sheets activate", "edit_sheets", draft=draft, action="activate", name=sheet)
        s = await attempt("edit_sheets delete", "edit_sheets", draft=draft, action="delete", name="TEST SHEET 2")
        if s:
            check("sheet deleted", "TEST SHEET 2" not in s["sheets"], s)
    r = await refused("edit_sheets", "confirm", draft=draft, action="delete", name=sheet)
    check("delete of a sheet with views needs confirm", *r)
    if dfacts["tables"]:
        tab = await attempt("set_table_cells", "set_table_cells", draft=draft, table=1,
                            cells=[{"row": 1, "col": 1, "value": "TEST CELL"}], add_rows=1)
        if tab:
            check("cell written + row added", tab["written"][0]["value"] == "TEST CELL" and tab["rows_added"] == 1,
                  tab)
        r = await refused("set_table_cells", "outside the table", draft=draft, table=1,
                          cells=[{"row": 999, "col": 1, "value": "x"}])
        check("cell outside the table refused", *r)
    else:
        print("SKIP set_table_cells: the draft has no tables")
    p = await attempt("set_drawing_properties", "set_drawing_properties", draft=draft,
                      properties={"Comments": "TEST COMMENT"})
    if p:
        check("property set in memory", (p["set"].get("Comments") or {}).get("value") == "TEST COMMENT", p)
    r = await refused("set_drawing_properties", "unknown properties", draft=draft, properties={"NoSuchProp": "x"})
    check("unknown property refused", *r)
    pic = await attempt("capture_drawing", "capture_drawing", draft=draft, sheet=sheet)
    if pic:
        check("sheet picture saved, view restored", Path(pic["path"]).is_file()
              and all(pic["restored"].values()), pic)


if __name__ == "__main__":
    args = sys.argv[1:]
    lib = args[args.index("--library") + 1] if "--library" in args else None
    asyncio.run(main(args[0], lib))
