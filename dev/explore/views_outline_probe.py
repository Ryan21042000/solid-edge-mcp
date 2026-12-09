"""Read-only: outline of a view's visible bodies (member GetRange2d vs view Range)."""
import win32com.client
from win32com.client import gencache
app = gencache.EnsureDispatch(win32com.client.GetActiveObject("SolidEdge.Application"))
doc = app.ActiveDocument; sh = doc.ActiveSheet
for v in sh.DrawingViews:
    r = [round(x * 1000, 2) for x in v.Range()[:4]]
    print(v.Name, "Range", r, "scale", v.ScaleFactor, "orient", v.ViewOrientation())
    top = v.ModelMembers.Item(1)
    try: print("  top GetRange2d", top.GetRange2d())
    except Exception as e: print("  top GetRange2d ERR", e)
    for k in top.ModelMembers:
        if int(k.ComponentType) != 7: continue
        try:
            g = k.GetRange2d()
            print("  ", k.ComponentName, [round(x * 1000, 2) for x in sum((list(p) for p in g), [])] if isinstance(g[0], tuple) else g)
        except Exception as e: print("  ", k.ComponentName, "ERR", e)
        break
    # edge extents
    xs, ys = [], []
    for ln in v.DVLines2d:
        a = ln.GetStartPoint(); b = ln.GetEndPoint(); xs += [a[0], b[0]]; ys += [a[1], b[1]]
    if xs:
        print("  DVLines extents (view coords?)", [round(min(xs)*1000,2), round(min(ys)*1000,2), round(max(xs)*1000,2), round(max(ys)*1000,2)])
        p = v.ViewToSheet(min(xs), min(ys)); q = v.ViewToSheet(max(xs), max(ys))
        print("  -> sheet", [round(c*1000,2) for c in p + q])
    break
print("dirty", doc.Dirty)
