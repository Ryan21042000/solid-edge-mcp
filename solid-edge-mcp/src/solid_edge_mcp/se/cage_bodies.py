"""Subdivision bodies for the tools that need a normal one.

[LIVE 2026-12-26, G106] A finished subdivision body still follows its cage, and Solid Edge lets nothing else be done to it: cuts, holes, unions,
splits, mirror, scale and thin wall all end in a bare E_FAIL. As the TOOL of a cut it works and stays as it is. So
    block A - body = a mould,   block B (inside A) - the mould = the body again, as a normal one, exactly, with all its faces.
The smooth body itself stays in the part as a hidden construction with its cage: the cage can still be reshaped and finished again."""
from __future__ import annotations

import uuid
from typing import Any

from . import design, part, subdivision
from ..core.util import safe

# tool -> its arguments that name bodies it changes or builds on
TOOLS = {"subtract": ("targets",), "cut_boxes": ("targets",), "union": ("bodies",), "intersect": ("target", "tools", "tool"),
         "split_body": ("body",), "extrude": ("body", "cut_bodies"), "revolve": ("body", "cut_bodies"), "loft": ("body",), "sweep": ("body",),
         "move_faces": ("body",), "add_holes": ("body",), "add_hole_feature": ("body",),
         "add_round": ("body",), "add_chamfer": ("body",), "add_variable_round": ("body",), "add_slot": ("body",), "add_groove": ("body",),
         "mirror_body": ("body",), "pattern_body": ("body",), "scale_body": ("body",), "thin_wall": ("body",), "cut_with_surface": ("body",),
         "thicken": ("body",), "add_seam": ("body",), "dome_face": ("body",), "replace_face": ("body",)}


def followers(doc: Any) -> dict[str, Any]:
    """{design body: its subdivision feature} of the finished bodies that still follow their cage."""
    tags = {}
    for f in subdivision.features(doc):
        for b in safe(lambda f=f: f.GetSubdivisionBodies()[2]) or ():
            tags[safe(lambda b=b: b.Tag)] = f
    tags.pop(None, None)
    found = {m.BodyName: tags.get(safe(lambda m=m: m.Body.Tag)) for m in part._design_models(doc, every=True)} if tags else {}
    return {n: f for n, f in found.items() if f is not None}


def named(tool: str, args: dict) -> list[str]:
    """The bodies a call works on, if Solid Edge would refuse subdivision bodies there."""
    if args.get("dry_run") or (tool == "move_faces" and not args.get("copy_name")):          # a plain move takes the cage along
        return []
    out = []
    for k in TOOLS.get(tool, ()):
        v = args.get(k)
        out += [v] if isinstance(v, str) else [x for x in v or [] if isinstance(x, str)]
    return out


def _free(taken: set[str], name: str) -> str:
    low = {t.lower() for t in taken}
    return next(n for n in (name, *(f"{name} {k}" for k in range(2, 1000))) if n.lower() not in low)


def make_normal(doc: Any, name: str, feature: Any) -> str:
    """The body `name` becomes a normal one. Returns the name of the hidden construction that keeps the cage."""
    def all_names() -> set[str]:
        return {m.BodyName for m in part._design_models(doc, every=True)}
    part._require_sync(doc)
    body, before = part._model_named(doc, name).Body, all_names()
    style, faces = safe(lambda: body.Style), body.Faces(1).Count
    lo, hi = ([c * 1000 for c in p] for p in part.body_range(body))
    blocks = [f"{n} {uuid.uuid4().hex[:8]}" for n in ("mould", "copy")]    # Solid Edge blocks the name of a body that was cut away whole
    try:
        for n, more in zip(blocks, (20.0, 10.0)):
            part.add_body(doc, n)
            part.add_panel(doc, *(a - more for a in lo), *(b - a + 2 * more for a, b in zip(lo, hi)))
        for target, tool in ((blocks[0], name), (blocks[1], blocks[0])):
            m = part._model_named(doc, target)
            m.Subtracts.Add(1, [m.Body], 1, [part._model_named(doc, tool).Body], [0], 1, 0)
        design._delete_entities(doc, [part._model_named(doc, blocks[0]).Body])
        new = [m for m in part._design_models(doc, every=True) if m.BodyName not in before]
        if len(new) != 1 or new[0].Body.Faces(1).Count != faces:
            raise RuntimeError("the copy did not come out as one body with the same faces")
    except Exception as e:
        part._PENDING_BODY.pop(doc.FullName, None)
        for n in all_names() - before:
            safe(lambda n=n: design._delete_entities(doc, [part._model_named(doc, n).Body]))
        raise RuntimeError(f"'{name}' still follows its subdivision cage, and Solid Edge couldn't make a normal body of it ({e}).") from e
    kept, old = _free(all_names(), f"{name} CAGE"), part._model_named(doc, name)      # fetched again: a delete makes the old reference stale
    old.BodyName = kept                                      # its name is needed for the new body
    doc.Constructions.ToggleToConstructions.Add(1, [old.Body])
    for b in feature.GetSubdivisionBodies()[2]:
        safe(lambda b=b: setattr(b, "Visible", False))
    new = next(m for m in part._design_models(doc, every=True) if m.BodyName not in before)
    part.give_name(doc, new, name)
    if style is not None:
        safe(lambda: setattr(new.Body, "Style", style))
    return kept


def loosen(doc: Any, tool: str, args: dict) -> list[str]:
    """Before a tool runs: the subdivision bodies it works on become normal ones. Returns a line for the user per body."""
    names = {n.strip().lower() for n in named(tool, args)}
    out = []
    for name, feat in followers(doc).items() if names else ():
        if name.lower() in names:
            kept, f = make_normal(doc, name, feat), feat.Name
            out.append(f"'{name}' is a normal body now. Its cage no longer moves it, but stays in the part, hidden ('{kept}'): for another shape "
                       f"change the cage (feature='{f}'), subd_finish it under a new name and cut again.")
    return out
