"""Throwaway: section view moved to another sheet via DrawingView.Sheet (the view properties' Sheet box)."""
import traceback
import win32com.client
from win32com.client import gencache
app = gencache.EnsureDispatch(win32com.client.GetActiveObject("SolidEdge.Application"))
doc = app.ActiveDocument; sh = doc.ActiveSheet
target = next(s for s in doc.Sheets if s.Name == "SECTION VIEWS")
print("source", sh.Name, sh.DrawingViews.Count, "target", target.Name, target.DrawingViews.Count)
mm = lambda v: v / 1000
box = lambda v: [round(x * 1000, 1) for x in v.Range()[:4]]
made = []; alerts = app.DisplayAlerts; app.DisplayAlerts = False
try:
    tv = sh.DrawingViews.AddPartView(doc.ModelLinks.Item(1), 4, 1 / 40, mm(380), mm(200), 0); made.append(tv)
    b = box(tv); cx = (b[0] + b[2]) / 2; cy = (b[1] + b[3]) / 2
    cp = tv.CuttingPlanes.Add(); cp.Profile.Lines2d.AddBy2Points(mm(b[0] - 5), mm(cy), mm(b[2] + 5), mm(cy))
    sv = cp.CreateView(0); made.append(sv); sv.SetOrigin(mm(380), mm(120)); sv.Update()
    print("section on", sv.Sheet.Name, box(sv))
    sv.Sheet = target
    print("after move: on", sv.Sheet.Name, "box", box(sv), "target views", target.DrawingViews.Count,
          "source views", sh.DrawingViews.Count, "uptodate", sv.IsUpToDate)
    sv.SetOrigin(mm(150), mm(150)); sv.Update(); print("placed", box(sv), "caption", sv.CaptionDisplayedTextPrimary)
    print("cutting plane still on source:", tv.CuttingPlanes.Count, "ViewSheetNumber text", cp.ViewSheetNumberDefinitionText)
    dv = target.DrawingViews.AddDetailView(sv, mm(150), mm(150), mm(4), 0.1, mm(250), mm(150), False); made.append(dv)
    dv.Update(); print("detail of section on", dv.Sheet.Name, box(dv), dv.CaptionDisplayedTextPrimary)
except Exception:
    traceback.print_exc()
finally:
    for v in reversed(made):
        try: v.Delete()
        except Exception as e: print("delete ERR", e)
    app.DisplayAlerts = alerts
    print("after cleanup: source", sh.DrawingViews.Count, "target", target.DrawingViews.Count, "sheets", doc.Sheets.Count)
