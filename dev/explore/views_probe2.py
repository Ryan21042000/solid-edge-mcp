import win32com.client
from win32com.client import gencache
app = gencache.EnsureDispatch(win32com.client.GetActiveObject("SolidEdge.Application"))
doc = app.ActiveDocument
def s(f):
    try: return f()
    except Exception as e: return f"ERR {e}"
def dump(m, depth=0):
    p = "  " * depth
    print(p, "member type", s(lambda: m.Type), "comp", s(lambda: m.ComponentName), "ctype", s(lambda: m.ComponentType),
          "file", s(lambda: m.FileName), "DisplayPart", s(lambda: m.DisplayPart), "DisplayType", s(lambda: m.DisplayType),
          "sub", s(lambda: m.ModelMembers.Count))
    if depth < 3:
        sub = s(lambda: m.ModelMembers)
        if not isinstance(sub, str):
            for c in sub: dump(c, depth + 1)
for i in (4, 6):
    sh = doc.Sheets.Item(i)
    for v in sh.DrawingViews:
        print("SHEET", sh.Name, v.Name, "Configuration=", s(lambda: v.Configuration),
              "RefByConfig=", s(lambda: v.ReferenceComponentsByConfigurations))
        for m in v.ModelMembers: dump(m, 1)
print("dirty", doc.Dirty)
