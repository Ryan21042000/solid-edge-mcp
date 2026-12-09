"""Drafting round 2 VIEWS spike (throwaway). Stage via argv: inventory | probe | section | detail | cleanup.
Runs on the ACTIVE draft; never saves."""
from __future__ import annotations
import sys, json
import pythoncom, win32com.client
from win32com.client import gencache

app = win32com.client.GetActiveObject("SolidEdge.Application")
app = gencache.EnsureDispatch(app)
doc = app.ActiveDocument
print("doc:", doc.Name, "dirty:", doc.Dirty)

def rng(v):
    r = v.Range()
    return [round(x * 1000, 1) for x in r[:4]]

def sheets():
    for sh in doc.Sheets:
        if int(sh.SectionType) == 1:  # working (check)
            yield sh

stage = sys.argv[1]
if stage == "inventory":
    for i in range(1, doc.Sheets.Count + 1):
        sh = doc.Sheets.Item(i)
        print(i, sh.Name, "section", sh.SectionType, "views", sh.DrawingViews.Count)
    sh = doc.ActiveSheet
    print("active:", sh.Name, "size", sh.SheetSetup.SheetWidth * 1000, sh.SheetSetup.SheetHeight * 1000)
    for v in sh.DrawingViews:
        print("  ", v.Name, "type", v.DrawingViewType, "scale", v.ScaleFactor, "box", rng(v),
              "members", v.ModelMembers.Count, "cut planes", v.CuttingPlanes.Count)
elif stage == "probe":
    sh = doc.ActiveSheet
    v = sh.DrawingViews.Item(int(sys.argv[2]))
    print("view", v.Name)
    names = [n for n in dir(v) if not n.startswith("_")]
    print("VIEW members:", [n for n in names if any(k in n.lower() for k in ("body", "show", "hide", "config", "member", "display", "visib", "part"))])
    for m in v.ModelMembers:
        mn = [n for n in dir(m) if not n.startswith("_")]
        print("MEMBER", m.Name if hasattr(m, "Name") else "?", mn)
        break
