"""open_3d_file: a STEP / SolidWorks / Parasolid ... file as a new, never saved part (gotchas G87).

The file itself is never opened: a copy in the scratch folder is, so a translator can't write anything beside the original.
[LIVE 2026-12-25] Documents.OpenWithTemplate(file, part template) makes a new synchronous part with one design body per
solid (1-4 s; 20 s for a 40 MB file). Body names of the file are lost. Two of 30 real files failed with E_FAIL. Parasolid (.x_t),
ACIS (.sat) and IGES come in exact as well; a .jt written by Solid Edge itself came in as a mesh (Model.IsFacetBody).
[LIVE 2026-12-26] .stl and .obj open too, one mesh body per separate piece. The files carry no unit: with an inch template an .stl was
read as inches, an .obj as mm. So the size is measured after opening; with `units` the copy is scaled and opened again when it is off."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import numpy as np

from . import part, templates
from .design import _construction_bodies
from ..core import environment
from ..core.com_worker import alive
from ..core.safety import quiet_alerts, register_tc_new_doc, require_allowed, unique_scratch_path
from ..core.util import safe

SOLIDS = {".step", ".stp", ".sldprt", ".x_t", ".x_b", ".xt", ".iges", ".igs", ".sat", ".prt", ".ipt", ".jt"}
MESHES = {".stl", ".obj"}
NOT_SOLIDS = {".3mf", ".ply", ".glb", ".gltf", ".fbx"}
MESH_UNITS = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}


def _stl_corners(data: bytes) -> np.ndarray | None:
    """The corners of a binary .stl as a view on `data` (writable for a bytearray); None = a text file."""
    n = int.from_bytes(data[80:84], "little") if len(data) >= 84 else -1
    if len(data) != 84 + 50 * n:
        return None
    return np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("p", "<f4", (3, 3)), ("a", "<u2")]), offset=84)["p"]


def _mesh_lines(data: bytes, ext: str) -> tuple[list[str], list[int], np.ndarray]:
    lines = data.decode("utf-8", "replace").splitlines()
    key = "vertex" if ext == ".stl" else "v"
    at = [i for i, ln in enumerate(lines) if ln.split(None, 1)[:1] == [key]]
    return lines, at, np.array([[float(v) for v in lines[i].split()[1:4]] for i in at]).reshape(-1, 3)


def mesh_size(path: Path) -> list[float]:
    """Overall size in the file's own numbers."""
    data = path.read_bytes()
    p = _stl_corners(data) if path.suffix.lower() == ".stl" else None
    p = _mesh_lines(data, path.suffix.lower())[2] if p is None else p.reshape(-1, 3)
    if not len(p):
        raise ValueError(f"No corner points in {path.name}.")
    return [float(v) for v in np.ptp(p.astype(float), axis=0)]


def scale_mesh(path: Path, factor: float) -> None:
    """Multiply every corner of the (copied) file by `factor`."""
    data, ext = bytearray(path.read_bytes()), path.suffix.lower()
    p = _stl_corners(data) if ext == ".stl" else None
    if p is not None:
        p *= np.float32(factor)
        path.write_bytes(data)
        return
    lines, at, pts = _mesh_lines(bytes(data), ext)
    for i, q in zip(at, pts * factor):
        w = lines[i].split()
        lines[i] = " ".join([w[0], *(repr(float(v)) for v in q), *w[4:]])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def check_file(path: str) -> Path:
    p = Path(path.strip().strip('"'))
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    ext = p.suffix.lower()
    if ext in NOT_SOLIDS:
        raise ValueError(f"Solid Edge can't open {ext}. Ask for a STEP file of the same model, or for .stl / .obj when it is a mesh.")
    if ext not in SOLIDS | MESHES:
        raise ValueError(f"open_3d_file takes {', '.join(sorted(SOLIDS | MESHES))}; got '{ext}'.")
    return p


def _open_copy(app: Any, copy: Path, tpl: Path, name: str) -> Any:
    n0 = app.Documents.Count
    try:
        with quiet_alerts(app):
            doc = app.Documents.OpenWithTemplate(str(copy), str(tpl))
    except Exception as e:  # noqa: BLE001
        if not alive(app):
            raise                                            # Solid Edge itself is gone: the worker says so, not the file
        raise RuntimeError(f"Solid Edge can't open {name} ({e}). Try a STEP file of the same model.") from e
    if doc is None and app.Documents.Count > n0:
        doc = app.ActiveDocument
    if doc is None:
        raise RuntimeError(f"Solid Edge opened nothing from {name}.")
    return doc


def _overall(doc: Any) -> list[float]:
    """Size of everything in the part, mm."""
    r = [part.body_range(b) for m in [*part.items(doc.Models), *_construction_bodies(doc)] if (b := safe(lambda m=m: m.Body)) is not None]
    if not r:
        raise RuntimeError("Solid Edge made no body from the file.")
    return [(max(hi[k] for _, hi in r) - min(lo[k] for lo, _ in r)) * 1000 for k in range(3)]


def open_3d_file(app: Any, path: str, template: str, units: str | None = None) -> dict:
    env = require_allowed(app, "new_part", "open_3d_file")
    src = check_file(path)
    mesh = src.suffix.lower() in MESHES
    if units is not None and units not in MESH_UNITS:
        raise ValueError(f"units must be one of {', '.join(MESH_UNITS)}.")
    if units is not None and not mesh:
        raise ValueError(f"units is only for .stl and .obj: a {src.suffix} file carries its own unit.")
    tc = env == environment.ONLINE
    tpl = templates.resolve_template(template, teamcenter=tc)
    if tpl.suffix.lower() != ".par":
        raise ValueError(f"Template must be a part template (.par): {tpl}")
    copy = unique_scratch_path("imports", src.stem, src.suffix.lower())
    shutil.copyfile(src, copy)
    doc = _open_copy(app, copy, tpl, src.name)
    size_note = None
    if mesh:
        raw, got = mesh_size(copy), _overall(doc)
        k = got[int(np.argmax(raw))] / max(raw)              # mm per number in the file, as Solid Edge read it
        if units and abs(k / MESH_UNITS[units] - 1) > 1e-4:
            with quiet_alerts(app):
                doc.Close(False)                             # our own part, opened a moment ago
            copy = unique_scratch_path("imports", src.stem, src.suffix.lower())
            shutil.copyfile(src, copy)
            scale_mesh(copy, MESH_UNITS[units] / k)
            doc = _open_copy(app, copy, tpl, src.name)
        read_as = units or next((u for u, v in MESH_UNITS.items() if abs(k / v - 1) < 1e-3), f"{k:.4g} mm")
        size_note = (f"A mesh file has no unit: 1 in the file = 1 {read_as} here, {' x '.join(f'{v:.4g}' for v in _overall(doc))} mm overall. "
                     "Not the real size? Open it again with units (Blender usually writes m).")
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
        out["note"] = ("Bodies marked mesh are triangles. recreate_shape turns them into real geometry in another part. A STEP file of the "
                       "same model, if there is one, gives the exact faces.")
    if size_note:
        out["size"] = size_note
    return out
