"""READ-ONLY 'watch' of what the user does by hand in Solid Edge: snapshot the active part, let the user act,
snapshot again, print the diff (bodies, features + their properties, PMI dimensions, variables).
Nothing is changed in Solid Edge.

Usage:
  .venv\\Scripts\\python.exe explore\\watch.py snap before     # saves logs/watch_before.json
  ... user does something in Solid Edge ...
  .venv\\Scripts\\python.exe explore\\watch.py snap after
  .venv\\Scripts\\python.exe explore\\watch.py diff before after
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

FEATURE_PROPS = ["Name", "EdgebarName", "SystemName", "Type", "Status", "Suppress", "FaceMoveType",
                 "ExtensionDistance", "OffsetDistance", "Distance", "Depth", "ExtentType", "Mode"]
DIM_PROPS = ["Name", "DisplayName", "Value", "Constraint", "DimensionType", "StatusOfDimension", "IsReadOnly",
             "Formula", "ExposeName", "Expose", "VariableTableName", "MeasurementAxisDirection",
             "ReferenceType", "TrackDistance", "UpdateStatus"]


def _val(o, p):
    v = safe(lambda: getattr(o, p))
    if v is None or isinstance(v, (int, float, str, bool)):
        return round(v, 9) if isinstance(v, float) else v
    return str(v)[:60]


def snapshot(app) -> dict:
    if safe(lambda: app.Documents.Count, 0) == 0:
        raise SystemExit("No document is open in Solid Edge: open the part to watch first.")
    doc = app.ActiveDocument
    out = {"document": doc.FullName, "dirty": safe(lambda: doc.Dirty), "bodies": {}, "features": [],
           "dimensions": [], "variables": {}}
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        out["bodies"][safe(lambda: m.BodyName)] = {
            "volume_mm3": round(b.Volume * 1e9, 3), "min_mm": [round(v * 1000, 4) for v in mn],
            "max_mm": [round(v * 1000, 4) for v in mx], "faces": safe(lambda: b.Faces(1).Count)}
    for f in items(doc.DesignEdgebarFeatures):
        out["features"].append({p: _val(f, p) for p in FEATURE_PROPS if safe(lambda: getattr(f, p)) is not None})
    pmi = safe(lambda: doc.PMI)
    dims = safe(lambda: pmi.Dimensions) if pmi is not None else None
    for d in (items(dims) if dims is not None else []):
        rec = {p: _val(d, p) for p in DIM_PROPS}
        rec["value_mm"] = round((safe(lambda: d.Value) or 0) * 1000, 4)
        rec["related"] = safe(lambda: d.GetRelatedCount())
        out["dimensions"].append(rec)
    for v in items(doc.Variables):
        n = safe(lambda: v.Name)
        if n:
            out["variables"][n] = {"value": _val(v, "Value"), "formula": _val(v, "Formula")}
    return out


def diff(a: dict, b: dict) -> dict:
    d: dict = {"document": [a["document"], b["document"]], "dirty": [a["dirty"], b["dirty"]]}
    d["bodies"] = {n: {"before": a["bodies"].get(n), "after": b["bodies"].get(n)}
                   for n in sorted(set(a["bodies"]) | set(b["bodies"])) if a["bodies"].get(n) != b["bodies"].get(n)}
    fa = {f.get("SystemName") or f.get("Name"): f for f in a["features"]}
    fb = {f.get("SystemName") or f.get("Name"): f for f in b["features"]}
    d["features_added"] = [fb[k] for k in fb if k not in fa]
    d["features_removed"] = [fa[k] for k in fa if k not in fb]
    d["features_changed"] = {k: {p: [fa[k].get(p), fb[k].get(p)] for p in set(fa[k]) | set(fb[k])
                                 if fa[k].get(p) != fb[k].get(p)} for k in fa if k in fb and fa[k] != fb[k]}
    da = {x["Name"]: x for x in a["dimensions"]}
    db = {x["Name"]: x for x in b["dimensions"]}
    d["dims_added"] = [db[k] for k in db if k not in da]
    d["dims_removed"] = [k for k in da if k not in db]
    d["dims_changed"] = {k: {p: [da[k].get(p), db[k].get(p)] for p in da[k] if da[k].get(p) != db[k].get(p)}
                         for k in da if k in db and da[k] != db[k]}
    d["variables_changed"] = {k: [a["variables"].get(k), b["variables"].get(k)]
                              for k in set(a["variables"]) | set(b["variables"])
                              if a["variables"].get(k) != b["variables"].get(k)}
    return d


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "snap":
        w = ComWorker()
        w.start()
        try:
            snap = w.submit(snapshot).result()
        finally:
            w.stop()
        path = ROOT / "logs" / f"watch_{sys.argv[2]}.json"
        path.write_text(json.dumps(snap, indent=1), encoding="utf-8")
        print(f"saved {path.name}: {snap['document']}  bodies={list(snap['bodies'])}  "
              f"features={len(snap['features'])}  dims={len(snap['dimensions'])}")
        for n, bd in snap["bodies"].items():
            print(f"  {n}: vol {bd['volume_mm3']:,.1f}  min {bd['min_mm']}  max {bd['max_mm']}")
        for x in snap["dimensions"]:
            print(f"  dim {x['Name']} ({x['DisplayName']}): {x['value_mm']} mm  constraint={x['Constraint']} "
                  f"status={x['StatusOfDimension']} type={x['DimensionType']}")
    elif cmd == "diff":
        a = json.loads((ROOT / "logs" / f"watch_{sys.argv[2]}.json").read_text(encoding="utf-8"))
        b = json.loads((ROOT / "logs" / f"watch_{sys.argv[3]}.json").read_text(encoding="utf-8"))
        print(json.dumps(diff(a, b), indent=1, default=str))
