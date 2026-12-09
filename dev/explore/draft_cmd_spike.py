"""Draft toolbox spike (throwaway): try each Draft command family live and print what happens.

Writes ONLY to a draft this script created itself (never saved; refused if it has a file path). The state file
remembers its name between runs. Stages (argv[1]):
  setup <part file name> <TC draft template, relative to the Teamcenter template root>
  inventory | <family stages added below> | cleanup
Part numbers / template names come from the command line, never from this file (company policy)."""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

import pythoncom
import win32com.client
from win32com.client import gencache

from solid_edge_mcp.core.util import items, safe

STATE = Path(r"C:\SE_MCP_Scratch\draft_spike_state.json")

app = gencache.EnsureDispatch(win32com.client.GetActiveObject("SolidEdge.Application"))


def mm(v: float) -> float:
    return round(v * 1000, 2)


def mine() -> object:
    """The spike's own draft: by the name in the state file, never saved (no path), a draft."""
    name = json.loads(STATE.read_text())["draft"]
    for d in items(app.Documents):
        if safe(lambda: d.Name) == name:
            if safe(lambda: d.Path):
                raise SystemExit(f"{name} has a path ({d.FullName}): not the spike's unsaved draft. Stop.")
            return gencache.EnsureDispatch(d)
    raise SystemExit(f"Spike draft {name} is not open. Run setup.")


def tryit(label: str, fn):
    """Run one probe; print the result or the raw COM error, never stop the stage."""
    try:
        out = fn()
        print(f"  OK   {label}: {out}")
        return out
    except pythoncom.com_error as e:
        hr, msg, exc, _ = e.args
        detail = exc[2] if exc else ""
        print(f"  FAIL {label}: HRESULT {hr & 0xFFFFFFFF:#010x} {msg} {detail}")
    except Exception as e:  # noqa: BLE001 - a spike reports everything
        print(f"  FAIL {label}: {type(e).__name__}: {e}")
    return None


def names(coll) -> list:
    return [safe(lambda: o.Name) for o in items(coll)] if coll is not None else None


# ---- stages ------------------------------------------------------------------------------------------------------
def setup(part_name: str, template: str) -> None:
    from solid_edge_mcp.se import templates
    from solid_edge_mcp.se.draft import add_views
    part = next((d for d in items(app.Documents) if safe(lambda: d.Name, "").lower() == part_name.lower()), None)
    if part is None:
        raise SystemExit(f"Open part not found: {part_name}")
    tpath = templates.resolve_template(template, teamcenter=True)
    doc = gencache.EnsureDispatch(app.Documents.Add("SolidEdge.DraftDocument", str(tpath)))
    doc.ModelLinks.Add(part.FullName)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"draft": doc.Name}))
    print("created", doc.Name, "from", tpath.name, "path:", repr(doc.Path))
    res = add_views(app, doc, ["top", "front", "right", "dimetric"])
    print("views:", json.dumps({k: res[k] for k in res if k in ("scale", "views", "sheet")}, default=str)[:600])


def inventory() -> None:
    doc = mine()
    print("draft", doc.Name, "sheets", doc.Sheets.Count)
    for sh in items(doc.Sheets):
        bg = safe(lambda: sh.Background)
        print(f"  sheet {sh.Name!r} section={sh.SectionType} {mm(sh.SheetSetup.SheetWidth)}x"
              f"{mm(sh.SheetSetup.SheetHeight)} bg={safe(lambda: bg.Name)} views={sh.DrawingViews.Count}")
    for coll in ("DimensionStyles", "TextStyles", "TextCharStyles", "DrawingViewStyles", "TableStyles", "LinearStyles",
                 "FillStyles", "HatchPatternStyles", "DashStyles", "SmartFrame2dStyles", "Blocks", "Tables",
                 "PartsLists", "SheetGroups", "Sections"):
        print(f"  {coll}: {names(safe(lambda: getattr(doc, coll)))}")
    sh = doc.ActiveSheet
    print("active sheet", sh.Name)
    for v in items(sh.DrawingViews):
        print(f"    view {v.Name!r} type={v.DrawingViewType} scale={v.ScaleFactor:.4f} caption={v.Caption!r} "
              f"style={safe(lambda: v.StyleName)} shading={safe(lambda: v.Shading)} gray={safe(lambda: v.ShadingGrayscale)}"
              f" box={[mm(x) for x in v.Range()[:4]]}")
    for coll in ("Dimensions", "TextBoxes", "Balloons", "Leaders", "BlockOccurrences", "Lines2d", "CenterLines",
                 "CenterMarks", "Symbols", "SmartFrames2d", "Images2d", "Groups"):
        c = safe(lambda: getattr(sh, coll))
        print(f"    {coll}: {safe(lambda: c.Count)}")


def _main_views(doc):
    sh = max((s for s in items(doc.Sheets) if s.SectionType == 0), key=lambda s: s.DrawingViews.Count)
    vs = list(items(sh.DrawingViews))
    princ = [v for v in vs if v.DrawingViewType == 1]
    box = {v.Name: [mm(x) for x in v.Range()[:4]] for v in vs}
    front = min(princ, key=lambda v: (box[v.Name][1], box[v.Name][0]))
    fb = box[front.Name]
    # top = same x range as the front, above it; right = same y range, to its right (folded views stay aligned)
    top = next(v for v in princ if v is not front and abs(box[v.Name][0] - fb[0]) < 0.5
               and abs(box[v.Name][2] - fb[2]) < 0.5 and box[v.Name][1] > fb[3])
    right = next(v for v in princ if v is not front and abs(box[v.Name][1] - fb[1]) < 0.5
                 and abs(box[v.Name][3] - fb[3]) < 0.5 and box[v.Name][0] > fb[2])
    dim = next(v for v in vs if v.DrawingViewType == 2)
    return sh, front, top, right, dim


def views() -> None:
    doc = mine()
    sh, front, top, right, dim = _main_views(doc)
    link = doc.ModelLinks.Item(1)
    dvs = sh.DrawingViews
    box = lambda v: [mm(x) for x in v.Range()[:4]]  # noqa: E731
    print("front", front.Name, box(front), "| top", top.Name, "| right", right.Name, "| dim", dim.Name)
    # A. grayscale shading on the pictorial view
    tryit("dim ShadingGrayscale=True", lambda: (setattr(dim, "ShadingGrayscale", True), dim.Update(),
                                                (dim.Shading, dim.ShadingGrayscale))[2])
    # B. an isometric view (igTopFrontRightView = 9), off the sheet's free corner
    iso = tryit("AddPartView iso 9", lambda: dvs.AddPartView(link, 9, 1 / 24, 0.38, 0.05, 0))
    if iso:
        tryit("iso type/scale/box", lambda: (iso.DrawingViewType, round(iso.ScaleFactor, 4), box(iso)))
        tryit("iso delete", lambda: iso.Delete())
    # C. caption
    tryit("front caption on", lambda: (setattr(front, "DisplayCaption", True),
                                       setattr(front, "CaptionDefinitionTextPrimary", "FRONT VIEW"),
                                       front.CaptionDisplayedTextPrimary, front.DisplayCaptionPrimary)[2:])
    tryit("front caption off", lambda: (setattr(front, "DisplayCaption", False), front.DisplayCaption)[1])
    # D. scale change on the parent: do the folded views follow?
    tryit("front scale 1:10", lambda: (setattr(front, "ScaleFactor", 0.1),
                                       [round(v.ScaleFactor, 4) for v in (front, top, right)], box(front), box(top)))
    tryit("front scale back 1:12", lambda: (setattr(front, "ScaleFactor", 1 / 12),
                                            [round(v.ScaleFactor, 4) for v in (front, top, right)]))
    # E. draw in view: the view's own sheet
    vsh = tryit("front.Sheet", lambda: front.Sheet)
    if vsh is not None:
        tryit("front.Sheet name/section", lambda: (vsh.Name, vsh.SectionType, vsh.Lines2d.Count))
        before = box(front)
        ln = tryit("view-sheet line (0,0)-(0.3,0)", lambda: vsh.Lines2d.AddBy2Points(0, 0, 0.3, 0))
        if ln:
            tryit("line range / front box before->after", lambda: ([mm(x) for x in ln.Range()[:4]], before, box(front)))
            tryit("SheetToView(front centre)", lambda: front.SheetToView(*(lambda b: ((b[0] + b[2]) / 2000,
                                                                                    (b[1] + b[3]) / 2000))(before)))
            tryit("delete line", lambda: ln.Delete())
    # F. lock
    tryit("LockView", lambda: (front.LockView, setattr(front, "LockView", True), front.LockView,
                               setattr(front, "LockView", False))[0:3:2])
    # G. detail envelope: what does it expose?
    det = tryit("AddDetailView", lambda: dvs.AddDetailView(front, 0.06, 0.09, 0.012, 1 / 4, 0.36, 0.05, False))
    if det:
        envs = front.DetailEnvelopes
        env = envs.Item(1) if envs.Count else None
        tryit("envelope", lambda: (envs.Count, env.Diameter * 1000, env.DisplayAsCircle, env.CaptionDisplayedText))
        tryit("env attrs", lambda: [n for n in dir(env) if not n.startswith("_")][:80])
        tryit("detail view type/box/sheet", lambda: (det.DrawingViewType, box(det), det.Sheet.Name,
                                                     det.Sheet.SectionType))
        tryit("detail CroppingBoundaryProfile", lambda: det.CroppingBoundaryProfile)
        tryit("detail delete", lambda: det.Delete())
    print("views now:", [v.Name for v in items(sh.DrawingViews)])


def views2() -> None:
    doc = mine()
    sh, front, top, right, dim = _main_views(doc)
    dvs = sh.DrawingViews
    box = lambda v: [mm(x) for x in v.Range()[:4]]  # noqa: E731
    # A. rectangular detail: circle detail, then redraw its envelope profile as a rectangle
    det = tryit("AddDetailView", lambda: dvs.AddDetailView(front, 0.06, 0.09, 0.012, 1 / 4, 0.36, 0.05, False))
    if det:
        env = front.DetailEnvelopes.Item(1)
        prof = env.Profile
        tryit("profile contents", lambda: (prof.Circles2d.Count, prof.Lines2d.Count,
                                           [mm(v) for v in prof.Circles2d.Item(1).GetCenterPoint()],
                                           mm(prof.Circles2d.Item(1).Radius)))
        def rect():
            prof.BeginEdit()
            prof.Circles2d.Item(1).Delete()
            x0, y0, x1, y1 = 0.05, 0.085, 0.075, 0.097   # sheet metres around the front's top-left corner
            for a, b, c, d in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
                prof.Lines2d.AddBy2Points(a, b, c, d)
            prof.Validate()
            prof.EndEdit()
            det.Update()
            return (prof.Circles2d.Count, prof.Lines2d.Count, env.DisplayAsCircle, box(det))
        tryit("rectangle envelope", rect)
        tryit("caption 'DETAIL A1'", lambda: (setattr(env, "CaptionDefinitionText", "A1"), env.CaptionDisplayedText,
                                              det.CaptionDefinitionTextPrimary, det.DisplayCaption))
        tryit("detail scale 1:2.5 (0.4)", lambda: (setattr(det, "ScaleFactor", 0.4), det.Update(), box(det)))
        input_hold = None  # noqa: F841 - leave the detail for a screenshot; deleted in cleanup
    # B. section: cutting plane through the middle of the front, section-only + caption
    b = box(front)
    cx = (b[0] + b[2]) / 2000
    def section():
        cp = front.CuttingPlanes.Add()
        cp.Profile.Lines2d.AddBy2Points(cx, b[3] / 1000 + 0.005, cx, b[1] / 1000 - 0.005)
        v = cp.CreateView(0)
        v.Update()
        return cp, v
    out = tryit("section via cutting plane", section)
    if out:
        cp, sec = out
        tryit("section type/box/SectionOnly", lambda: (sec.DrawingViewType, box(sec), sec.SectionOnly))
        tryit("SectionOnly=True", lambda: (setattr(sec, "SectionOnly", True), sec.Update(), sec.SectionOnly, box(sec)))
        tryit("section caption", lambda: (sec.CaptionDefinitionTextPrimary, sec.CaptionDisplayedTextPrimary,
                                          sec.DisplayCaption))
        tryit("cut plane caption", lambda: (cp.Caption if hasattr(cp, "Caption") else None,))
    # C. auxiliary fold off the dimetric? needs an edge: try the right view's top edge
    rb = box(right)
    tryit("AddByAuxiliaryFold(right)", lambda: box(dvs.AddByAuxiliaryFold(right, rb[0] / 1000, rb[3] / 1000,
                                                                       rb[2] / 1000, rb[3] / 1000 - 0.01,
                                                                       rb[2] / 1000 + 0.04, rb[3] / 1000 + 0.04)))
    # D. break lines on the front (horizontal break of the long direction)
    tryit("BreakLinePairs.Add", lambda: front.BreakLinePairs.Add.__doc__)
    tryit("BrokenOutSectionProfiles.Add", lambda: front.BrokenOutSectionProfiles.Add.__doc__)
    print("views now:", [(v.Name, v.DrawingViewType, box(v)) for v in items(sh.DrawingViews)])


def picture(sheet_name: str = "", out: str = r"C:\SE_MCP_Scratch\draft_spike_sheet.emf") -> None:
    """Render a sheet of the spike draft to an EMF file via the clipboard (the user's clipboard text is restored)."""
    import win32clipboard as cb
    doc = mine()
    sh = next(s for s in items(doc.Sheets) if s.Name == sheet_name) if sheet_name else doc.ActiveSheet
    cb.OpenClipboard()
    try:
        saved = cb.GetClipboardData(cb.CF_UNICODETEXT) if cb.IsClipboardFormatAvailable(cb.CF_UNICODETEXT) else None
    finally:
        cb.CloseClipboard()
    sh.CopyEMFToClipboard()
    cb.OpenClipboard()
    try:
        data = cb.GetClipboardData(cb.CF_ENHMETAFILE)
        cb.EmptyClipboard()
        if saved is not None:
            cb.SetClipboardData(cb.CF_UNICODETEXT, saved)
    finally:
        cb.CloseClipboard()
    Path(out).write_bytes(data)
    print("emf bytes:", len(data), "->", out, "| clipboard text restored:", saved is not None)


def shot(sheet_name: str = "", out: str = r"C:\SE_MCP_Scratch\draft_spike_sheet.png") -> None:
    """Picture of a sheet of the spike draft: activate it in the draft's own window, fit, SaveAsImage."""
    doc = mine()
    sh = next(s for s in items(doc.Sheets) if s.Name == sheet_name) if sheet_name else doc.ActiveSheet
    sh.Activate()
    win = doc.Windows.Item(1)
    tryit("fit", lambda: win.View.Fit() if hasattr(win, "View") else win.Fit())
    tryit("SaveAsImage", lambda: win.SaveAsImage(out, 1800, 1100))
    print("->", out, Path(out).exists())


def _edges(v):
    """View edges with body name, type, sheet-mm end points (via ViewToSheet)."""
    out = []
    for ln in items(v.DVLines2d):
        x1, y1 = ln.GetStartPoint(); x2, y2 = ln.GetEndPoint()
        s1 = v.ViewToSheet(x1, y1); s2 = v.ViewToSheet(x2, y2)
        mem = safe(lambda: ln.ModelMember)
        out.append({"ln": ln, "body": safe(lambda: mem.ComponentName), "ctype": safe(lambda: mem.ComponentType), "etype": safe(lambda: ln.EdgeType),
                    "p1": (mm(s1[0]), mm(s1[1])), "p2": (mm(s2[0]), mm(s2[1]))})
    return out


def dims() -> None:
    doc = mine()
    sh, front, top, right, dim = _main_views(doc)
    k = front.ScaleFactor
    es = _edges(front)
    bodies = {}
    for e in es:
        bodies.setdefault(e["body"], []).append(e)
    print("front edges:", len(es), {b: len(v) for b, v in bodies.items()}, "edge types", sorted({e["etype"] for e in es}))
    tryit("member names", lambda: [(m.ComponentName, m.ComponentType, [(b.ComponentName, b.ComponentType) for b in items(m.ModelMembers)]) for m in items(front.ModelMembers)][:12])
    vert = [e for e in es if abs(e["p1"][0] - e["p2"][0]) < 0.01]
    horiz = [e for e in es if abs(e["p1"][1] - e["p2"][1]) < 0.01]
    # leg inner faces: the two vertical edges nearest the middle among the LEG body's lines, at the floor half
    legs = sorted((e for e in vert if "LEG" in str(e["body"]).upper()), key=lambda e: e["p1"][0])
    print("leg verticals x:", [e["p1"][0] for e in legs])
    xs = sorted({e["p1"][0] for e in legs})
    mid = (xs[0] + xs[-1]) / 2
    inner_l = max((e for e in legs if e["p1"][0] < mid), key=lambda e: e["p1"][0])
    inner_r = min((e for e in legs if e["p1"][0] > mid), key=lambda e: e["p1"][0])
    D = sh.Dimensions
    def dist(a, b, vertical=False, track=None):
        pa = ((a["p1"][0] + a["p2"][0]) / 2000, (a["p1"][1] + a["p2"][1]) / 2000)
        pb = ((b["p1"][0] + b["p2"][0]) / 2000, (b["p1"][1] + b["p2"][1]) / 2000)
        d = D.AddDistanceBetweenObjects(a["ln"].Reference, pa[0], pa[1], 0, False, b["ln"].Reference, pb[0], pb[1], 0, False)
        if vertical:
            d.MeasurementAxisDirection = True
        if track is not None:
            d.TrackDistance = track
        return d
    d1 = tryit("clearance between legs (horizontal)", lambda: dist(inner_l, inner_r))
    if d1:
        tryit("value in / style", lambda: (round(d1.Value / 0.0254, 4), d1.Style.Name if d1.Style else None,
                                           d1.DimensionType))
        tryit("style object + text scale 1.5 + suffix", lambda: (
            setattr(d1, "Style", doc.DimensionStyles.Item(doc.DimensionStyles.Count)), setattr(d1, "TextScale", 1.5),
            setattr(d1, "SuffixString", " CLEARANCE"), d1.SuffixDisplayedText, d1.Style.Name)[3:])
        tryit("override text", lambda: (setattr(d1, "OverrideString", "50 TYP."), d1.OverrideString,
                                        setattr(d1, "OverrideString", ""))[1])
        tryit("prefix", lambda: (setattr(d1, "PrefixString", "(2X) "), d1.PrefixDisplayedText))
        tryit("range mm", lambda: [mm(x) for x in d1.Range()[:4]])
    # floor to apron bottom: lowest horizontal (floor/leg bottom) to the apron's lowest horizontal
    low = min(horiz, key=lambda e: e["p1"][1])
    apr = [e for e in horiz if "APRON" in str(e["body"]).upper()]
    if apr:
        ab = min(apr, key=lambda e: e["p1"][1])
        d2 = tryit("floor to apron bottom (vertical)", lambda: dist(low, ab, vertical=True))
        if d2:
            tryit("value in", lambda: round(d2.Value / 0.0254, 4))
    # length of one edge
    lng = max(horiz, key=lambda e: abs(e["p2"][0] - e["p1"][0]))
    d3 = tryit("AddLength(longest horizontal)", lambda: D.AddLength(lng["ln"].Reference))
    if d3:
        tryit("length value in", lambda: round(d3.Value / 0.0254, 4))
    # coordinate (ordinate) dims from the left leg's outer edge
    outer_l = min(legs, key=lambda e: e["p1"][0])
    def coord():
        o = D.AddCoordinateOrigin(outer_l["ln"].Reference, outer_l["p1"][0] / 1000, outer_l["p1"][1] / 1000, 0, False)
        c = D.AddCoordinate(o, 0, 0, 0, False, inner_l["ln"].Reference, inner_l["p1"][0] / 1000,
                            inner_l["p1"][1] / 1000, 0, False)
        return o.DimensionType, c.DimensionType, round(c.Value / 0.0254, 4)
    tryit("coordinate origin + coordinate", coord)
    # do detail / section views expose edges?
    for v in items(sh.DrawingViews):
        if v.DrawingViewType in (3, 4, 5):
            tryit(f"view type {v.DrawingViewType} {v.Name} edges", lambda: (v.DVLines2d.Count,
                                                                         safe(lambda: v.GraphicMembers.Count),
                                                                         safe(lambda: v.ModelMembers.Count)))
    print("dimensions on sheet:", sh.Dimensions.Count)


def annots() -> None:
    doc = mine()
    sh, front, top, right, dim = _main_views(doc)
    es = _edges(front)
    stone = max((e for e in es if e["body"] == "STONE TOP" and abs(e["p1"][1] - e["p2"][1]) < 0.01),
                key=lambda e: e["p1"][1])                      # top edge of the stone
    legs = sorted((e for e in es if e["body"] == "LEG" and abs(e["p1"][0] - e["p2"][0]) < 0.01),
                  key=lambda e: e["p1"][0])
    box = lambda o: [mm(x) for x in o.Range()[:4]]  # noqa: E731
    # 1. text box
    def text():
        t = sh.TextBoxes.Add(0.18, 0.108, 0)
        t.Text = "NOTE: TEXT BOX TRIAL"
        return t, (t.Text, mm(t.Height), mm(t.Width), safe(lambda: t.TextScale), box(t))
    out = tryit("TextBoxes.Add + Text", text)
    if out:
        t = out[0]
        tryit("text scale 1.5 / rotation", lambda: (setattr(t, "TextScale", 1.5), box(t)))
        tryit("text style names on the doc / active", lambda: (doc.TextStyles.Active if hasattr(doc.TextStyles, "Active")
                                                             else None))
        tryit("multi-line text", lambda: (setattr(t, "Text", "LINE ONE\r\nLINE TWO"), box(t)))
    # 2. callout with leader to the stone's top edge
    sx = (stone["p1"][0] + stone["p2"][0]) / 2 + 20
    def callout():
        b = sh.Balloons.AddByTerminator(stone["ln"].Reference, sx / 1000, stone["p1"][1] / 1000, 0, False)
        b.Callout = True
        b.BalloonText = "3/4\" STONE TOP"
        return b, (b.Callout, b.BalloonType, b.BalloonDisplayedText, b.VertexCount, box(b))
    out = tryit("callout (Balloon.AddByTerminator + Callout)", callout)
    if out:
        b = out[0]
        tryit("vertices", lambda: b.GetVertices())
        tryit("move text: Move(from,to)", lambda: (b.Move(sx / 1000, stone["p1"][1] / 1000, 0.20, 0.112), box(b)))
    # 3. balloon with item number text
    def balloon():
        b = sh.Balloons.AddByTerminator(legs[0]["ln"].Reference, legs[0]["p1"][0] / 1000,
                                        (legs[0]["p1"][1] + legs[0]["p2"][1]) / 2000, 0, False)
        b.BalloonText = "1"
        return b.BalloonType, b.Callout, b.BalloonDisplayedText, box(b)
    tryit("balloon to leg", balloon)
    # 4. leader alone
    tryit("Leaders.AddByTerminator", lambda: box(sh.Leaders.AddByTerminator(
        legs[-1]["ln"].Reference, legs[-1]["p1"][0] / 1000, (legs[-1]["p1"][1] + legs[-1]["p2"][1]) / 2000, 0, False,
        0.195, 0.07, 0)))
    # 5. center line between the left leg's two vertical edges
    tryit("CenterLines.AddBetweenTwoLines(left leg)", lambda: box(sh.CenterLines.AddBetweenTwoLines(
        legs[0]["ln"].Reference, legs[1]["ln"].Reference)))
    # 6. center mark at a free point
    tryit("CenterMarks.Add", lambda: box(sh.CenterMarks.Add(0.19, 0.03, 0)))
    print("sheet now: text", sh.TextBoxes.Count, "balloons", sh.Balloons.Count, "leaders", sh.Leaders.Count,
          "centerlines", sh.CenterLines.Count, "centermarks", sh.CenterMarks.Count)


def blocks(library: str, label: str = "", grain: str = "", arrow: str = "") -> None:
    """Import a .dft block library (read only), then place three of its blocks: a label, a grain arrow, an arrow."""
    doc = mine()
    tryit(f"import library {library}", lambda: doc.Blocks.AddBlockByFile(library).Name)
    sh, front, top, right, dim = _main_views(doc)
    box = lambda o: [mm(x) for x in o.Range()[:4]]  # noqa: E731
    blk = {b.Name: b for b in items(doc.Blocks)}
    wrapper = next((n for n in blk if n.isdigit()), None)
    if wrapper:
        tryit(f"delete wrapper block {wrapper}", lambda: (blk[wrapper].Delete(), label in names(doc.Blocks),
                                                          len(names(doc.Blocks)))[1:])
    ob = doc.Blocks.Item(label)
    tryit("label block default view / views", lambda: (safe(lambda: ob.DefaultView.Name),
                                                 [safe(lambda: v.Name) for v in items(ob.Views)]))
    fb = box(front)
    cx, cy = (fb[0] + fb[2]) / 2000, (fb[1] + fb[3]) / 2000
    # 1. on the sheet, centre of the front view
    occ = tryit("sheet occurrence (label)", lambda: sh.BlockOccurrences.Add(label, cx, cy - 0.01))
    if occ:
        tryit("occ box / scale", lambda: (box(occ), safe(lambda: occ.Scale), safe(lambda: occ.BlockView.Name)))
    # 2. inside the top view (draw in view), at the view's origin, scale 1
    tb = box(top)
    vocc = tryit("view occurrence (grain)", lambda: top.Sheet.BlockOccurrences.Add(
        grain, 0, 0))
    if vocc:
        tryit("view occ box (view coords) / top box before->after", lambda: (box(vocc), tb, box(top)))
        tryit("view occ scale 12 (model-size text?)", lambda: (setattr(vocc, "Scale", 12) if hasattr(vocc, "Scale")
                                                             else vocc.Scale(12), box(vocc), box(top)))
    # 3. occurrence params: scale + rotation on the sheet
    tryit("sheet occurrence rotated 90, scale 2", lambda: box(sh.BlockOccurrences.Add(arrow, 0.19, 0.05, None, 2.0,
                                                                                    1.5707963)))
    print("sheet occurrences", sh.BlockOccurrences.Count, "| top view-sheet occurrences",
          top.Sheet.BlockOccurrences.Count)


def rest() -> None:
    doc = mine()
    sh, front, top, right, dim = _main_views(doc)
    box = lambda o: [mm(x) for x in o.Range()[:4]]  # noqa: E731
    # ---- 2D geometry on the sheet: rectangle, circle, arc, line style, fill
    L2 = sh.Lines2d
    x0, y0, x1, y1 = 0.300, 0.020, 0.340, 0.045
    rect = tryit("rectangle (4 lines)", lambda: [L2.AddBy2Points(a, b, c, d) for a, b, c, d in
                                                 ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0))])
    if rect:
        tryit("line style attrs", lambda: (rect[0].Style.LinearName, rect[0].Style.Width, rect[0].Style.LinearColor))
        tryit("set Phantom + width", lambda: (setattr(rect[0].Style, "LinearName", "Phantom"),
                                               setattr(rect[0].Style, "Width", 0.0005),
                                               rect[0].Style.LinearName, rect[0].Style.Width)[2:])
        bnd = tryit("Boundaries2d.AddByObjects(rect)", lambda: sh.Boundaries2d.AddByObjects(4, rect))
        if bnd is None:
            bnd = tryit("Boundaries2d.AddByPoints(inside)", lambda: sh.Boundaries2d.AddByPoints(1, [x0 + 0.01],
                                                                                              [y0 + 0.01]))
        if bnd:
            tryit("boundary area / style attrs", lambda: (round(bnd.Area * 1e6, 1),
                                                          [n for n in dir(bnd.Style) if not n.startswith("_")][:40]))
            tryit("fill name", lambda: (setattr(bnd.Style, "FillName", "ANSI31(Iron)") if hasattr(bnd.Style, "FillName")
                                        else None, safe(lambda: bnd.Style.FillName)))
    tryit("circle", lambda: box(sh.Circles2d.AddByCenterRadius(0.36, 0.03, 0.008)))
    tryit("arc", lambda: box(sh.Arcs2d.AddByCenterStartEnd(0.385, 0.03, 0.395, 0.03, 0.385, 0.04)))
    # ---- sheets
    def new_sheet():
        s = doc.Sheets.AddSheet("TRIAL SHEET", 0)
        s.SheetSetup.SheetWidth = sh.SheetSetup.SheetWidth
        s.SheetSetup.SheetHeight = sh.SheetSetup.SheetHeight
        return s
    ns = tryit("AddSheet working", new_sheet)
    if ns:
        bgs = {b.Name: b for b in items(doc.Sections.BackgroundSection.Sheets)} if safe(
            lambda: doc.Sections.BackgroundSection) else {}
        tryit("background sheets", lambda: list(bgs))
        tryit("set background = source's", lambda: (setattr(ns, "Background", sh.Background), ns.Background.Name,
                                                    ns.BackgroundVisible))
        tryit("rename sheet", lambda: (setattr(ns, "Name", "TRIAL RENAMED"), ns.Name))
        tryit("size", lambda: (mm(ns.SheetSetup.SheetWidth), mm(ns.SheetSetup.SheetHeight)))
        tryit("delete sheet", lambda: ns.Delete())
    # ---- tables
    for t in items(doc.Tables):
        def info(t=t):
            nr, nc = t.Rows.Count, t.Columns.Count
            heads = [safe(lambda: t.Columns.Item(c).HeaderRowValue) or safe(lambda: t.Columns.Item(c).Header)
                     for c in range(1, nc + 1)]
            first = [safe(lambda: t.Cell(1, c).value) for c in range(1, nc + 1)]
            pg = safe(lambda: t.Pages.Item(1))
            return (t.Name, nr, nc, heads, first, safe(lambda: pg.Sheet.Name) if pg else None,
                    safe(lambda: t.TableStyle))
        tryit("table", info)
    mat = next((t for t in items(doc.Tables) if t.Rows.Count >= 6), None)
    if mat:
        tryit("write cell (2,2)", lambda: (setattr(mat.Cell(2, 2), "value", "TRIAL VALUE"), mat.Cell(2, 2).value,
                                           mat.Cell(2, 1).value))
    # ---- title block: what the background's text boxes reference
    bg = sh.Background
    texts = [(safe(lambda: tb.Text) or "")[:70] for tb in items(bg.TextBoxes)]
    print("  background text boxes with property text:", [t for t in texts if "%{" in t][:30])
    tryit("draft property sets", lambda: [(ps.Name, [p.Name for p in items(ps)][:25]) for ps in items(doc.Properties)])


def cleanup() -> None:
    doc = mine()
    name = doc.Name
    doc.Close(False)
    STATE.unlink(missing_ok=True)
    print("closed without saving:", name)


STAGES = {"setup": setup, "inventory": inventory, "views": views, "views2": views2, "picture": picture,
          "shot": shot, "dims": dims, "annots": annots, "blocks": blocks, "rest": rest, "cleanup": cleanup}

if __name__ == "__main__":
    try:
        STAGES[sys.argv[1]](*sys.argv[2:])
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
