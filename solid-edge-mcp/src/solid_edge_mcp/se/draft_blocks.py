"""place_block (round 3, 2026-12-09): place a block of the draft, or one imported from a block library .dft
(user decision D2: the library is only READ - Teamcenter's local cached copy included; its modified time is
checked before / after). API: docs/draft_commands.md section 4. Runs on the COM worker thread.

1.0.4 (user 2026-12-22): centre a block on a body, several placements per call, only the blocks that are used stay
in the draft, list a library's blocks (names cached: one import takes 5 - 7 s, G78)."""
from __future__ import annotations

import json
import math
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from ..core.paths import DATA_DIR
from ..core.safety import quiet_alerts
from ..core.util import items, safe
from . import draft_items as I
from .draft_views import body_members, find_view, unit_factor, visible_outline_view

ITEM_KEYS = {"block", "sheet", "place_mm", "view", "at", "body", "offset", "scale", "rotation_deg"}
CACHE = DATA_DIR / "block_libraries.json"


def check_library(path: str) -> Path:
    p = Path(str(path).strip().strip('"'))
    if p.suffix.lower() != ".dft":
        raise ValueError(f"A block library is a drawing file (.dft): {p}")
    if not p.is_file():
        raise ValueError(f"Block library not found: {p}")
    return p.resolve()          # AddBlockByFile needs a full path (0x80030003 on a relative one)


def check_placement(place_mm: list[float] | None, view: str | None, at: list[float] | None,
                    body: str | None = None, offset: list[float] | None = None) -> None:
    on_sheet, in_view = place_mm is not None, view is not None
    if on_sheet == in_view:
        raise ValueError("Give exactly one placement: place_mm = [x, y] on the sheet, or view + body (centred on that "
                         "body) / view + at = [x, y] (model units inside that view; the block moves and scales with "
                         "the view).")
    if on_sheet and (at is not None or body is not None or offset is not None):
        raise ValueError("at / body / offset place a block inside a view: give view, not place_mm.")
    if on_sheet and len(place_mm) != 2:
        raise ValueError("place_mm = [x, y] in sheet mm.")
    if in_view and (body is None) == (at is None):
        raise ValueError("A block inside a view needs body = <name> (centred on it) or at = [x, y] (model units from "
                         "the left / bottom of the bodies shown), one of them.")
    if at is not None and len(at) != 2:
        raise ValueError("at = [x, y] in model units.")
    if offset is not None and (body is None or len(offset) != 2):
        raise ValueError("offset = [dx, dy] in model units goes with body.")


def placements(block: str | None, blocks: list[dict] | None, common: dict) -> list[dict]:
    """The placements of one call: `block` alone, or the `blocks` list with `common` as defaults. All checked."""
    if (block is None) == (not blocks):
        raise ValueError("Give block (one) or blocks = [{\"block\", \"view\", \"body\", ...}] (several).")
    if block is not None:
        todo = [{**common, "block": block}]
    else:
        if any(common.get(k) is not None for k in ("place_mm", "at", "body", "offset")):
            raise ValueError("With blocks, the positions (place_mm / at / body / offset) go inside each entry.")
        todo = []
        for i, d in enumerate(blocks, 1):
            bad = set(d) - ITEM_KEYS if isinstance(d, dict) else {"not a dict"}
            if bad or not d.get("block"):
                raise ValueError(f"blocks[{i}]: needs \"block\"; allowed keys {sorted(ITEM_KEYS)}; got {d!r}.")
            base = {**common, "view": None} if "place_mm" in d and "view" not in d else common
            todo.append({**base, **d})
    for i, d in enumerate(todo, 1):
        try:
            check_placement(d["place_mm"], d["view"], d["at"], d["body"], d["offset"])
            if not d["scale"] or float(d["scale"]) <= 0:
                raise ValueError(f"scale must be positive, got {d['scale']!r}.")
        except ValueError as e:
            raise ValueError(f"blocks[{i}] ({d['block']}): {e}" if blocks else str(e)) from None
    return todo


def seen(box: tuple | None) -> bool:
    """A body hidden behind others reports the box 0, 0, 0, 0 (live 2026-12-22, G78)."""
    return bool(box) and (abs(box[2] - box[0]) > 1e-9 or abs(box[3] - box[1]) > 1e-9)


def fits(box_mm: tuple | None, body_mm: tuple | None) -> bool | None:
    """The block lies inside the body's box (0.1 mm slack)."""
    if not box_mm or not body_mm:
        return None
    return (box_mm[0] >= body_mm[0] - 0.1 and box_mm[1] >= body_mm[1] - 0.1
            and box_mm[2] <= body_mm[2] + 0.1 and box_mm[3] <= body_mm[3] + 0.1)


# ---- library name cache --------------------------------------------------------------------------------------
def _stamp(lib: Path) -> list:
    st = lib.stat()
    return [st.st_mtime_ns, st.st_size]


def _read_cache() -> dict:
    try:
        data = json.loads(CACHE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def cached_names(lib: Path) -> list[str] | None:
    """Block names of a library read before; None when never read or the file changed since."""
    e = _read_cache().get(str(lib).lower())
    return e["blocks"] if isinstance(e, dict) and e.get("stamp") == _stamp(lib) else None


def remember_names(lib: Path, names: list[str]) -> None:
    data = _read_cache()
    data[str(lib).lower()] = {"stamp": _stamp(lib), "blocks": names}
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass                    # only a speed-up


def split_import(before: set[str], after: set[str], stem: str) -> tuple[str | None, list[str]]:
    """(the wrapper block named after the library file, if it came in; the other new blocks, sorted)."""
    new = after - before
    wrapper = next((n for n in new if n.lower() == stem.lower()), None)
    return wrapper, sorted(n for n in new if n != wrapper)


# ---- COM -----------------------------------------------------------------------------------------------------
def _names(doc: Any) -> set[str]:
    return {str(safe(lambda: b.Name)) for b in items(doc.Blocks)}


def _nested(doc: Any, name: str) -> set[str]:
    """Names of the blocks drawn inside this block (all levels)."""
    out: set[str] = set()
    todo = [name]
    while todo:
        blk = safe(lambda: doc.Blocks.Item(todo.pop()))
        for bv in items(safe(lambda: blk.Views)) if safe(lambda: blk.Views) is not None else []:
            occs = safe(lambda: bv.BlockOccurrences)
            for o in items(occs) if occs is not None else []:
                n = safe(lambda: str(o.Block.Name))
                if n and n not in out:
                    out.add(n)
                    todo.append(n)
    return out


def _import(doc: Any, lib: Path) -> tuple[list[str], list[str]]:
    """Import the library's blocks -> (new block names, every block name in the library). The wrapper block is
    deleted (its blocks stay). A block the draft already has is not imported again. Imported from a temporary
    copy: Solid Edge writes a .dxf beside the file it imports (G78), never beside the user's library."""
    before = _names(doc)
    mtime = os.path.getmtime(lib)
    tmp = Path(tempfile.mkdtemp(prefix="se_mcp_blocks_"))
    try:
        try:
            shutil.copyfile(lib, tmp / lib.name)
        except PermissionError as e:
            raise RuntimeError(f"The block library can't be read (open in another program?): {lib} ({e})") from e
        doc.Blocks.AddBlockByFile(str(tmp / lib.name))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    wrapper, imported = split_import(before, _names(doc), lib.stem)
    inside = _nested(doc, wrapper) if wrapper else set()
    if wrapper:
        safe(lambda: doc.Blocks.Item(wrapper).Delete())
    if os.path.getmtime(lib) != mtime:
        _remove_blocks(doc, imported)
        raise RuntimeError(f"The block library's modified time changed while importing: {lib}. Stopped.")
    names = sorted(inside | set(imported))
    if wrapper:
        remember_names(lib, names)
    return imported, names


def _remove_blocks(doc: Any, names: list[str]) -> None:
    """Take imported block definitions out again (a failed placement leaves nothing, R4)."""
    for n in names:
        safe(lambda: doc.Blocks.Item(n).Delete())


def list_blocks(app: Any, doc: Any, library: str | None = None) -> dict:
    """Block names of a library (cached; else imported into the draft and taken out again) or of the draft."""
    if not library:
        return {"blocks": sorted(_names(doc)), "source": "draft"}
    lib = check_library(library)
    names = cached_names(lib)
    if names is None:
        with quiet_alerts(app):
            imported, names = _import(doc, lib)
            _remove_blocks(doc, imported)
        left = sorted(set(imported) & _names(doc))
        if left:
            return {"blocks": names, "source": str(lib), "left_in_draft": left}
    return {"blocks": names, "source": str(lib)}


def _target(doc: Any, d: dict, f: float) -> dict:
    """Where one placement goes: target sheet space, point (m), and for a body its box (view space, mm)."""
    from .draft import _sheet
    if d["view"] is None:
        x, y = d["place_mm"]
        sh = _sheet(doc, d["sheet"])
        return {"sheet": sh, "target": sh, "x": x / 1000, "y": y / 1000, "where": {"place_mm": list(d["place_mm"])}}
    sh, v = find_view(doc, d["view"], d["sheet"])
    out = {"sheet": sh, "target": v.Sheet, "where": {"view": str(v.Name)}}
    if d["body"] is None:
        x0, y0, _, _ = visible_outline_view(v)
        out.update(x=x0 + float(d["at"][0]) * f / 1000, y=y0 + float(d["at"][1]) * f / 1000)
        out["where"]["at"] = list(d["at"])
        return out
    shown = {n: m for n, m in body_members(v).items() if safe(lambda: bool(m.DisplayPart), True)}
    name = next((n for n in shown if n.lower() == str(d["body"]).strip().lower()), None)
    if name is None:
        raise ValueError(f"No body '{d['body']}' shown in view '{v.Name}'. Bodies shown: {sorted(shown)}.")
    box = safe(lambda: shown[name].GetRange2d())
    if not seen(box):
        raise ValueError(f"'{name}' can't be seen in view '{v.Name}' (hidden behind other bodies): use another view, "
                         "or place the block with at = [x, y].")
    dx, dy = d["offset"] or (0, 0)
    out.update(x=(box[0] + box[2]) / 2 + float(dx) * f / 1000, y=(box[1] + box[3]) / 2 + float(dy) * f / 1000,
               body_box=tuple(c * 1000 for c in box[:4]))
    out["where"].update(body=name, **({"offset": list(d["offset"])} if d["offset"] else {}))
    return out


def _place(doc: Any, d: dict, t: dict, made: list) -> dict:
    blk = doc.Blocks.Item(d["block"])
    bview = safe(lambda: str(blk.DefaultView.Name)) or "View1"
    occs = t["target"].BlockOccurrences
    occ = occs.Add(d["block"], t["x"], t["y"], bview, float(d["scale"]), math.radians(float(d["rotation_deg"])))
    made.append(occ)
    box = I._box(occ)
    if "body_box" in t:                      # a block's origin is not its middle: centre its box on the point
        if not box:
            raise RuntimeError(f"The size of block '{d['block']}' can't be read, so it can't be centred.")
        ox, oy = occ.GetOrigin()
        occ.SetOrigin(ox + t["x"] - (box[0] + box[2]) / 2000, oy + t["y"] - (box[1] + box[3]) / 2000)
        box = I._box(occ)
    out = {"block": d["block"], "id": I.make_id("block", I.item_key(occ, int(occs.Count))),
           "fingerprint": I.fingerprint("block", box), "sheet": str(t["sheet"].Name), **t["where"],
           "scale": float(d["scale"]), "rotation_deg": float(d["rotation_deg"]), "box_mm": box}
    if "body_box" in t and not d["offset"]:       # an offset block may sit beside the body on purpose
        out["fits_body"] = fits(box, t["body_box"])
    return out


def place_blocks(app: Any, doc: Any, block: str | None = None, library: str | None = None, sheet: str | None = None,
                 place_mm: list[float] | None = None, view: str | None = None, at: list[float] | None = None,
                 scale: float = 1.0, rotation_deg: float = 0.0, units: str = "mm", body: str | None = None,
                 offset: list[float] | None = None, blocks: list[dict] | None = None) -> dict:
    """Block occurrences on a sheet (sheet mm) or inside a view (centred on a body, or a model position; they move
    with the view). All or nothing: a failure takes out every occurrence and imported block of this call (R4)."""
    f = unit_factor(units)
    todo = placements(block, blocks, {"sheet": sheet, "place_mm": place_mm, "view": view, "at": at, "body": body,
                                      "offset": offset, "scale": scale, "rotation_deg": rotation_deg})
    lib = check_library(library) if library else None
    targets = [_target(doc, d, f) for d in todo]       # every position checked before anything is imported
    wanted = {d["block"] for d in todo}
    missing = sorted(wanted - _names(doc))
    if missing and lib is None:
        have = sorted(_names(doc))
        raise ValueError(f"No block '{missing[0]}' in this draft (give library=<.dft> to import it). "
                         f"Blocks: {have[:60]}{' ...' if len(have) > 60 else ''}")
    known = cached_names(lib) if missing and lib else None
    if known is not None and set(missing) - set(known):
        raise ValueError(f"The library has no block '{sorted(set(missing) - set(known))[0]}'. Its blocks: {known}")
    imported: list[str] = []
    with quiet_alerts(app):
        try:
            if missing:
                new, names = _import(doc, lib)
                imported.extend(new)
                gone = sorted(wanted - _names(doc))
                if gone:
                    raise ValueError(f"The library has no block '{gone[0]}'. Its blocks: {names}")
            with I.created() as made:
                placed = [_place(doc, d, t, made) for d, t in zip(todo, targets)]
        except Exception:
            _remove_blocks(doc, imported)
            raise
        if imported:                          # keep what this call uses, like dragging one block in by hand
            keep = set(wanted).union(*(_nested(doc, n) for n in wanted))
            _remove_blocks(doc, [n for n in imported if n not in keep])
            imported = sorted(set(imported) & _names(doc))
    out: dict = placed[0] if blocks is None else {"placed": placed, "count": len(placed)}
    out["units"] = units
    if lib is not None:
        out.update(library=str(lib), imported=imported)
        if not missing:
            out["library_note"] = "The blocks were already in the draft: the library was not read."
    if any(d["view"] is not None for d in todo):
        out["note"] = ("Placed inside the view: it moves / scales with the view; get_draft_info lists it under "
                       "view_items (pass view= to move / delete it).")
    if any(p.get("fits_body") is False for p in placed):
        out["size_note"] = "fits_body false = the block is larger than the body in this view: pick a smaller block."
    return out
