"""Throwaway VIEWS spike on the ACTIVE draft's active sheet: test front view -> section (cutting plane) ->
detail view -> per-view body hide. Everything it adds is deleted at the end. Never saves."""
import traceback
import win32com.client
from win32com.client import gencache
app = gencache.EnsureDispatch(win32com.client.GetActiveObject("SolidEdge.Application"))
doc = app.ActiveDocument
sh = doc.ActiveSheet
print("doc", doc.Name, "sheet", sh.Name, "dirty", doc.Dirty, "views", sh.DrawingViews.Count)
mm = lambda v: v / 1000
def box(v):
    r = v.Range(); return [round(x * 1000, 1) for x in r[:4]]
def nlines(v):
    return sum(getattr(v, c).Count for c in ("DVLines2d", "DVArcs2d", "DVCircles2d", "DVBSplineCurves2d"))
made = []   # views to delete, newest last
cps = []
alerts = app.DisplayAlerts
app.DisplayAlerts = False
try:
    dvs = sh.DrawingViews
    link = doc.ModelLinks.Item(1)
    S = 1 / 40
    tv = dvs.AddPartView(link, 4, S, mm(380), mm(200), 0); made.append(tv)
    print("TEST front", tv.Name, "box", box(tv), "origin", [round(x*1000,1) for x in tv.GetOrigin()], "lines", nlines(tv))
    b = box(tv); cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2

    # --- body hide (B) on the test view
    try:
        top = tv.ModelMembers.Item(1)
        kids = {k.ComponentName: k for k in top.ModelMembers}
        before = nlines(tv)
        k = kids["MIRROR GLASS"]; k.DisplayPart = False; tv.Update()
        after = nlines(tv)
        print("HIDE MIRROR GLASS: lines", before, "->", after, "DisplayPart now", k.DisplayPart, "box", box(tv))
        # show only BACK PNL
        for n, kk in kids.items():
            if int(kk.ComponentType) == 7:
                kk.DisplayPart = (n == "BACK PNL")
        tv.Update()
        print("ONLY BACK PNL: lines", nlines(tv), "box", box(tv))
        for n, kk in kids.items():
            if int(kk.ComponentType) == 7: kk.DisplayPart = True
        tv.Update(); print("ALL BACK: lines", nlines(tv), "box", box(tv))
    except Exception:
        traceback.print_exc()

    # --- section: horizontal cut line through the middle of the test view
    try:
        cp = tv.CuttingPlanes.Add(); cps.append(cp)
        prof = cp.Profile
        print("cutting plane added; profile", prof is not None)
        w = (b[2] - b[0]) / 2 + 5
        ln = prof.Lines2d.AddBy2Points(mm(cx - w), mm(cy), mm(cx + w), mm(cy))
        print("line", ln.Name if hasattr(ln, "Name") else ln)
        try:
            print("validate", prof.Validate())
        except Exception as e: print("validate ERR", e)
        try: prof.EndEdit()
        except Exception as e: print("EndEdit ERR", e)
        sv = cp.CreateView(0); made.append(sv)
        print("section view", sv.Name, "type", sv.DrawingViewType, "uptodate", sv.IsUpToDate)
        try:
            sv.SetOrigin(mm(380), mm(120)); sv.Update()
        except Exception as e: print("place/update ERR", e)
        print("section box", box(sv), "lines", nlines(sv), "scale", sv.ScaleFactor, "caption", sv.CaptionDisplayedTextPrimary)
        print("cp ViewSide", cp.ViewSide, "caption", cp.CaptionDisplayedText)
    except Exception:
        traceback.print_exc()

    # --- detail of the test view: centre at the view's top-right area
    try:
        dx, dy = b[2] - 4, b[3] - 4
        dv = dvs.AddDetailView(tv, mm(dx), mm(dy), mm(5), 4 * S, mm(330), mm(250), False); made.append(dv)
        print("detail", dv.Name, "type", dv.DrawingViewType, "scale", dv.ScaleFactor, "box", box(dv), "lines", nlines(dv),
              "caption", dv.CaptionDisplayedTextPrimary)
    except Exception:
        traceback.print_exc()
    print("views now", sh.DrawingViews.Count, [v.Name for v in sh.DrawingViews])
    input("Look at the sheet in Solid Edge, then press Enter to delete the test views...") if False else None
finally:
    for v in reversed(made):
        try: v.Delete(); print("deleted", v)
        except Exception as e: print("delete ERR", e)
    for cp in cps:
        try: cp.Delete()
        except Exception: pass
    app.DisplayAlerts = alerts
    print("views after cleanup", sh.DrawingViews.Count, [v.Name for v in sh.DrawingViews], "dirty", doc.Dirty)
