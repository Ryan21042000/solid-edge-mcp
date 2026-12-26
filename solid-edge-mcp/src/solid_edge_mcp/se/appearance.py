"""Material and colors (2026-12-13, explore/style_spike.py, offline scratch; G68).
- app.GetMaterialTable(): GetMaterialLibraryList() -> ((names...), n); GetMaterialListFromLibrary(lib) -> (n, names);
  GetCurrentMaterialName(doc); ApplyMaterialToDoc(doc, material, library) sets the PART's material (its density and
  face style come with it). Never Add / Delete / Set* on the table (they write the user's material LIBRARY files).
- doc.FaceStyles: named styles (Red, Blue (clear), ...); FaceStyles.Add(name, "") + DiffuseRed/Green/Blue (0..1)
  makes one IN the part (AmbientRed/... start at 1 = white: a dark brown came out pale tan, 2026-12-26); Body.Style = style colors a body, Face.Style a face.
"""
from __future__ import annotations

from typing import Any

from . import part
from .design import _factor
from ..core.util import safe


COLORS = ("Red", "Green", "Blue")
AMBIENT = 0.85              # of the color, as in Solid Edge's own "Red"
FINISHES = {"gloss": (1.0, 0.9), "satin": (0.35, 0.4), "matte": (0.06, 0.05)}     # (highlight, shininess); a new style is gloss


def _table(app: Any) -> Any:
    return app.GetMaterialTable()


def list_materials(app: Any, doc: Any | None, library: str | None = None) -> dict:
    mt = _table(app)
    libs = list((safe(lambda: mt.GetMaterialLibraryList()) or ((), 0))[0] or [])
    out: dict[str, Any] = {"libraries": libs}
    if doc is not None:
        out["document"] = doc.FullName
        out["current_material"] = safe(lambda: mt.GetCurrentMaterialName(doc)) or None
    wanted = [library] if library else libs
    mats = {}
    for lib in wanted:
        if lib not in libs:
            raise ValueError(f"No material library '{lib}'. Libraries: {libs}")
        r = safe(lambda lib=lib: mt.GetMaterialListFromLibrary(lib))
        mats[lib] = list(r[1]) if r and r[1] else []
    out["materials"] = mats
    return out


def set_material(doc: Any, material: str, library: str | None = None) -> dict:
    mt = _table(doc.Application)
    libs = list((safe(lambda: mt.GetMaterialLibraryList()) or ((), 0))[0] or [])
    found = []
    for lib in ([library] if library else libs):
        r = safe(lambda lib=lib: mt.GetMaterialListFromLibrary(lib))
        names = list(r[1]) if r and r[1] else []
        for n in names:
            if n.lower() == material.strip().lower():
                found.append((lib, n))
    if not found:
        raise ValueError(f"No material '{material}'" + (f" in library '{library}'" if library else "") +
                         ". list_materials shows what exists.")
    if len(found) > 1 and not library:
        raise ValueError(f"'{material}' is in several libraries {[lib for lib, _ in found]}: pass library=...")
    lib, name = found[0]
    before = safe(lambda: mt.GetCurrentMaterialName(doc)) or None
    mt.ApplyMaterialToDoc(doc, name, lib)
    after = safe(lambda: mt.GetCurrentMaterialName(doc)) or None
    return {"document": doc.FullName, "material_before": before, "material": after, "library": lib,
            "check": "ok" if (after or "").lower() == name.lower() else "MISMATCH"}


def _rgb_style(doc: Any, rgb: list[float], finish: str = "gloss") -> Any:
    if len(rgb) != 3 or any(not 0 <= float(v) <= 255 for v in rgb):
        raise ValueError("rgb must be [r, g, b], each 0..255.")
    r, g, b = (int(round(float(v))) for v in rgb)
    if finish not in FINISHES:
        raise ValueError(f"finish must be one of {sorted(FINISHES)}.")
    name = f"RGB {r} {g} {b}" + ("" if finish == "gloss" else f" {finish}")
    fs = doc.FaceStyles
    for i in range(1, fs.Count + 1):
        if safe(lambda i=i: fs.Item(i).StyleName) == name:
            st = fs.Item(i)
            if all(safe(lambda c=c: getattr(st, f"Ambient{c}")) == 1.0 for c in COLORS):    # made before the ambient color was set
                _ambient(st, r, g, b)
            return st
    st = fs.Add(name, "")
    st.DiffuseRed, st.DiffuseGreen, st.DiffuseBlue = r / 255.0, g / 255.0, b / 255.0
    _ambient(st, r, g, b)
    if finish != "gloss":
        light, st.Shininess = FINISHES[finish]
        for c in COLORS:
            setattr(st, f"Specular{c}", light)
    return st


def _ambient(st: Any, *rgb: int) -> None:
    """A new style has a WHITE ambient color, which washes every color out; Solid Edge's own styles use about the color itself."""
    for c, v in zip(COLORS, rgb):
        setattr(st, f"Ambient{c}", AMBIENT * v / 255.0)


def _named_style(doc: Any, name: str) -> Any:
    fs = doc.FaceStyles
    names = []
    for i in range(1, fs.Count + 1):
        n = safe(lambda i=i: fs.Item(i).StyleName)
        names.append(n)
        if (n or "").lower() == name.strip().lower():
            return fs.Item(i)
    raise ValueError(f"No face style '{name}' in this part. Styles: {sorted(x for x in names if x)}; or pass rgb.")


def set_color(doc: Any, body: str, style: str | None = None, rgb: list[float] | None = None,
              side: str | None = None, at: list | None = None, units: str = "mm", finish: str | None = None) -> dict:
    """Color a whole body, or some of its faces (side / at). finish: only with rgb."""
    part._require_sync(doc)
    if (style is None) == (rgb is None):
        raise ValueError("Pass exactly one of style (a face style name, e.g. 'Red', 'Blue (clear)') or rgb=[r, g, b].")
    if style and finish:
        raise ValueError("finish goes with rgb; a named style has its own.")
    st = _named_style(doc, style) if style else _rgb_style(doc, rgb or [], finish or "gloss")
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    f = _factor(units)
    if side is None and at is None:
        m.Body.Style = st
        return {"document": doc.FullName, "body": name, "style": safe(lambda: st.StyleName), "applied_to": "body",
                "check": "ok" if safe(lambda: m.Body.Style.StyleName) == safe(lambda: st.StyleName) else "MISMATCH"}
    from .faces import _faces_for
    faces = _faces_for(m, side, at, f, units, "set_color")
    for fc in faces:
        fc.Style = st
    ok = all(safe(lambda fc=fc: fc.Style.StyleName) == safe(lambda: st.StyleName) for fc in faces)
    return {"document": doc.FullName, "body": name, "style": safe(lambda: st.StyleName),
            "applied_to": f"{len(faces)} face(s)", "check": "ok" if ok else "MISMATCH"}


def list_styles(doc: Any) -> list[str]:
    fs = doc.FaceStyles
    return sorted(n for n in (safe(lambda i=i: fs.Item(i).StyleName) for i in range(1, fs.Count + 1)) if n)
