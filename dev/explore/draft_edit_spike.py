"""Draft spike round 3 (throwaway): the commands draft_commands.md still lists as untried, before the drawing edit
tools are built (plan 2026-12-09-drawing-edit-tools, Task 1). Reuses draft_cmd_spike's own unsaved draft
(setup / mine / cleanup there). Stages (argv[1]):
  arcs     - angle / radius / diameter dimensions on the views' arcs and circles
  table    - Rows.Add / Columns.Add on a template table (then deleted again)
  order    - a sheet-order property or method on Sheet / Sheets
  zoom     - save / restore the draft window's zoom (Window.View members)
  keys     - a stable key on Dimension / TextBox / Balloon / BlockOccurrence
Run: solid-edge-mcp\\.venv\\Scripts\\python.exe dev\\explore\\draft_edit_spike.py <stage>"""
from __future__ import annotations

import sys

from draft_cmd_spike import _main_views, app, items, mine, mm, safe, tryit  # noqa: F401


def _members(obj, words=("order", "index", "position", "key", "name", "id", "zoom", "camera", "fit", "scale")):
    """Dispatch member names that contain one of the words (from the type info)."""
    out = set()
    try:
        ti = obj._oleobj_.GetTypeInfo()
        attr = ti.GetTypeAttr()
        for i in range(attr.cFuncs):
            fd = ti.GetFuncDesc(i)
            n = ti.GetNames(fd.memid)[0]
            if any(w in n.lower() for w in words):
                out.add(n)
    except Exception as e:  # noqa: BLE001
        out.add(f"<no type info: {e}>")
    return sorted(out)


def arcs() -> None:
    doc = mine()
    sh, front, top, right, dim = _main_views(doc)
    dims = sh.Dimensions
    for v in (front, top, right):
        a = list(items(v.DVArcs2d))
        c = list(items(v.DVCircles2d))
        print(f"{v.Name}: {len(a)} arcs, {len(c)} circles, {v.DVLines2d.Count} lines")
        if a:
            arc = a[0]
            print("  arc members:", _members(arc, ("radius", "center", "angle", "point")))
            d = tryit("AddRadius(arc)", lambda: dims.AddRadius(arc.Reference))
            if d is not None:
                tryit("  radius value mm", lambda: mm(d.Value))
                tryit("  delete", lambda: d.Delete())
            d = tryit("AddRadialDiameter(arc)", lambda: dims.AddRadialDiameter(arc.Reference))
            if d is not None:
                tryit("  value mm", lambda: mm(d.Value)); tryit("  delete", lambda: d.Delete())
        if c:
            circ = c[0]
            d = tryit("AddCircularDiameter(circle)", lambda: dims.AddCircularDiameter(circ.Reference))
            if d is not None:
                tryit("  value mm", lambda: mm(d.Value)); tryit("  delete", lambda: d.Delete())
        ln = list(items(v.DVLines2d))
        # two non-parallel lines for an angle
        pair = None
        for i in range(len(ln)):
            for j in range(i + 1, len(ln)):
                (x1, y1), (x2, y2) = ln[i].GetStartPoint(), ln[i].GetEndPoint()
                (x3, y3), (x4, y4) = ln[j].GetStartPoint(), ln[j].GetEndPoint()
                cross = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
                if abs(cross) > 1e-9:
                    pair = (ln[i], ln[j]); break
            if pair:
                break
        if pair:
            p, q = pair
            px, py = v.ViewToSheet(*p.GetStartPoint())
            qx, qy = v.ViewToSheet(*q.GetEndPoint())
            d = tryit("AddAngleBetweenObjects", lambda: dims.AddAngleBetweenObjects(
                p.Reference, px, py, 0, False, q.Reference, qx, qy, 0, False))
            if d is not None:
                tryit("  angle value (rad)", lambda: d.Value); tryit("  delete", lambda: d.Delete())
    print("dimensions left on the sheet:", sh.Dimensions.Count)


def table() -> None:
    doc = mine()
    t = next(iter(items(doc.Tables)), None)
    if t is None:
        print("no table"); return
    r0, c0 = t.Rows.Count, t.Columns.Count
    print("table", safe(lambda: t.Name), r0, "x", c0, "members:", _members(t.Rows, ("add", "count", "item")))
    row = tryit("Rows.Add()", lambda: t.Rows.Add())
    if row is None:
        row = tryit("Rows.Add(1)", lambda: t.Rows.Add(1))
    print("  rows now", t.Rows.Count)
    if t.Rows.Count > r0:
        tryit("  write new cell", lambda: setattr(t.Cell(t.Rows.Count, 1), "value", "spike"))
        tryit("  read back", lambda: t.Cell(t.Rows.Count, 1).value)
        tryit("  delete row", lambda: t.Rows.Item(t.Rows.Count).Delete())
        print("  rows after delete", t.Rows.Count)
    col = tryit("Columns.Add()", lambda: t.Columns.Add())
    print("  columns now", t.Columns.Count)
    if t.Columns.Count > c0:
        tryit("  delete column", lambda: t.Columns.Item(t.Columns.Count).Delete())


def order() -> None:
    doc = mine()
    sh = doc.ActiveSheet
    print("Sheet members:", _members(sh))
    print("Sheets members:", _members(doc.Sheets, ("order", "move", "index", "position", "reorder")))
    tryit("Sheet.Number", lambda: sh.Number)
    tryit("Sheet.Index", lambda: sh.Index)


def zoom() -> None:
    doc = mine()
    w = doc.Windows.Item(1)
    v = w.View
    print("Window members:", _members(w))
    print("View members:", _members(v, ("zoom", "camera", "fit", "scale", "origin", "range", "pan", "get", "set")))
    cam = tryit("View.GetCamera()", lambda: v.GetCamera())
    tryit("View.Fit()", lambda: v.Fit())
    if cam is not None:
        tryit("View.SetCamera(*cam)", lambda: v.SetCamera(*cam))
        tryit("camera restored", lambda: list(v.GetCamera()) == list(cam))


def keys() -> None:
    doc = mine()
    sh, front, top, right, dim = _main_views(doc)
    tb = sh.TextBoxes.Add(0.05, 0.05, 0)
    tb.Text = "spike key"
    for label, obj in (("TextBox", tb), ("Dimension", next(iter(items(sh.Dimensions)), None)),
                       ("Balloon", next(iter(items(sh.Balloons)), None)),
                       ("BlockOccurrence", next(iter(items(sh.BlockOccurrences)), None))):
        if obj is None:
            print(label, ": none on the sheet"); continue
        print(label, "members:", _members(obj, ("key", "name", "id", "index", "reference")))
        for m in ("Name", "Key", "Index", "ID"):
            tryit(f"  {label}.{m}", lambda m=m: getattr(obj, m))
        tryit(f"  {label}.GetReferenceKey", lambda: obj.GetReferenceKey())
    tb.Delete()


STAGES = {"arcs": arcs, "table": table, "order": order, "zoom": zoom, "keys": keys}

if __name__ == "__main__":
    STAGES[sys.argv[1]](*sys.argv[2:])
