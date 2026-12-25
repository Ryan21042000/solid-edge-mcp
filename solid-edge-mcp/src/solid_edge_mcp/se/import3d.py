"""open_3d_file: a STEP / SolidWorks / Parasolid ... file as a new, never saved part (gotchas G87).

The file itself is never opened: a copy in the scratch folder is, so a translator can't write anything beside the original.
[LIVE 2026-12-25] Documents.OpenWithTemplate(file, part template) makes a new synchronous part with one design body per
solid (1-4 s; 20 s for a 40 MB file). Body names of the file are lost. Two of 30 real files failed with E_FAIL. Parasolid (.x_t),
ACIS (.sat) and IGES come in exact as well; a .jt written by Solid Edge itself came in as a mesh (Model.IsFacetBody)."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from . import part, templates
from .design import _construction_bodies
from ..core import environment
from ..core.com_worker import alive
from ..core.safety import quiet_alerts, register_tc_new_doc, require_allowed, unique_scratch_path
from ..core.util import safe

SOLIDS = {".step", ".stp", ".sldprt", ".x_t", ".x_b", ".xt", ".iges", ".igs", ".sat", ".prt", ".ipt", ".jt"}
NOT_SOLIDS = {".stl", ".obj", ".3mf", ".ply", ".glb", ".gltf", ".fbx"}


def check_file(path: str) -> Path:
    p = Path(path.strip().strip('"'))
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    ext = p.suffix.lower()
    if ext in NOT_SOLIDS:
        raise ValueError(f"{ext} files hold a mesh (triangles), not solids: there are no exact faces to read. Ask for a STEP "
                         "file of the same model.")
    if ext not in SOLIDS:
        raise ValueError(f"open_3d_file takes {', '.join(sorted(SOLIDS))}; got '{ext}'.")
    return p


def open_3d_file(app: Any, path: str, template: str) -> dict:
    env = require_allowed(app, "new_part", "open_3d_file")
    src = check_file(path)
    tc = env == environment.ONLINE
    tpl = templates.resolve_template(template, teamcenter=tc)
    if tpl.suffix.lower() != ".par":
        raise ValueError(f"Template must be a part template (.par): {tpl}")
    copy = unique_scratch_path("imports", src.stem, src.suffix.lower())
    shutil.copyfile(src, copy)
    n0 = app.Documents.Count
    try:
        with quiet_alerts(app):
            doc = app.Documents.OpenWithTemplate(str(copy), str(tpl))
    except Exception as e:  # noqa: BLE001
        if not alive(app):
            raise                                            # Solid Edge itself is gone: the worker says so, not the file
        raise RuntimeError(f"Solid Edge can't open {src.name} ({e}). Try a STEP file of the same model.") from e
    if doc is None and app.Documents.Count > n0:
        doc = app.ActiveDocument
    if doc is None:
        raise RuntimeError(f"Solid Edge opened nothing from {src.name}.")
    if safe(lambda: doc.ModelingMode) not in (1, None):
        safe(lambda: setattr(doc, "ModelingMode", 1))
    safe(lambda: doc.SuspendLiveRules(True))
    if tc and not safe(lambda: doc.Path):
        register_tc_new_doc(doc)
    bodies = []
    for m in part._design_models(doc):
        lo, hi = part.body_range(m.Body)
        bodies.append({"name": safe(lambda m=m: m.BodyName), "faces": m.Body.Faces(1).Count,
                       "size_mm": [round((b - a) * 1000, 3) for a, b in zip(lo, hi)],
                       "min_mm": [round(a * 1000, 3) for a in lo],
                       **({"mesh": True} if safe(lambda m=m: m.IsFacetBody) else {})})
    cons = [safe(lambda c=c: c.BodyName) or safe(lambda c=c: c.Name) for c in _construction_bodies(doc)]
    out = {"document": doc.FullName or doc.Name, "source": str(src), "environment": env, "saved": False, "bodies": bodies,
           "next": "recreate_shape (native rebuild in another part), read_shape, or work on these bodies directly."}
    if cons:
        out["construction_bodies"] = cons
    if not bodies:
        out["note"] = "No solid bodies in the file (surfaces or a mesh only)."
    elif any("mesh" in b for b in bodies):
        out["note"] = ("Bodies marked mesh are triangles without exact faces: they can't be read or rebuilt. Ask for a STEP file of "
                       "the same model.")
    return out
