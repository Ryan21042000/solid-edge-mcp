"""Spike 2026-12-04 (draft_dims_probe follow-up): AddDistanceBetweenObjects between two HORIZONTAL lines measured the
horizontal distance between the pick points (1.06 in instead of 24 in). Read the axis properties of the sheet's
dimensions, then try MeasurementAxisEx / MeasurementAxis on the wrong ones (unsaved draft only).
Usage: ...python.exe dev\explore\draft_dims_axis.py <draft> <sheet>"""
from __future__ import annotations

import asyncio
import json
import os
import sys

from solid_edge_mcp import server
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se.session import resolve_document

PROPS = ("Value", "MeasurementAxis", "MeasurementAxisDirection", "MeasurementAxisEx", "TrackDistance",
         "AbsoluteTrackDistance", "DimensionType", "Type")


def read(d):
    return {k: safe(lambda k=k: getattr(d, k)) for k in PROPS}


def job(app, draft, sheet):
    doc = resolve_document(app, draft)
    if os.path.isabs(safe(lambda: doc.FullName, "") or "") or doc.Type != 2:
        raise RuntimeError("unsaved draft only")
    sh = next(s for s in items(doc.Sheets) if s.Name == sheet)
    ds = list(items(sh.Dimensions))
    out = {"before": [read(d) for d in ds], "trials": []}
    for idx in (1, 2):          # height, depth
        d = ds[idx]
        for prop, val in (("MeasurementAxisEx", 2), ("MeasurementAxisEx", 1), ("MeasurementAxisEx", 3),
                          ("MeasurementAxisEx", 0), ("MeasurementAxis", True), ("MeasurementAxis", False),
                          ("MeasurementAxisDirection", True), ("MeasurementAxisDirection", False)):
            try:
                setattr(d, prop, val)
                r = read(d)
                out["trials"].append([idx, prop, val, round(r["Value"] / 0.0254, 4), r["MeasurementAxisEx"],
                                      r["MeasurementAxis"], r["MeasurementAxisDirection"]])
            except Exception as e:  # noqa: BLE001
                out["trials"].append([idx, prop, val, f"ERR {e!r:.120}"])
    return out


if __name__ == "__main__":
    server.worker.start()
    try:
        print(json.dumps(asyncio.run(server.worker.run(lambda app: job(app, sys.argv[1], sys.argv[2]))), default=str))
    finally:
        server.worker.stop()
