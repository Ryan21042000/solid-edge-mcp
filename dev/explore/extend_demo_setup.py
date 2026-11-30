"""Set up a clean scratch part for the user's Extend demo (2026-11-24): ONE arc surface (R925, chord 600, bulging
to -y, 400 high; area 244420.043 mm2), view fitted, saved, left open and active. After the user extends an edge in
the UI, run explore/extend_probe.py on it (read-only). Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "extend_demo", ".par")))
        prof = doc.ProfileSets.Add().Profiles.Add(part.resolve_plane(doc, "top")[0])
        prof.Arcs2d.AddByCenterStartEnd(0.0, 0.875, -0.3, 0.0, 0.3, 0.0)
        assert prof.End(0) == 0
        f = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, 0.4, False)
        safe(lambda: setattr(prof, "Visible", False))
        safe(lambda: setattr(doc.PMI, "ShowDimensions", False))
        doc.Save()
    se_doc.fit_view(doc)
    fs = f.Faces(1)
    return {"doc": doc.FullName, "surface": safe(lambda: f.Name),
            "area_mm2": round(sum(fs.Item(i).Area for i in range(1, fs.Count + 1)) * 1e6, 3)}


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1))
    finally:
        w.stop()
