"""import_mesh: what to do with every piece of an .obj file, decided without Solid Edge (tools/mesh_file.py builds them).

A piece is a whole body, a half or quarter to mirror, a coarse cage to smooth first, a plain part to rebuild with exact faces, or a question for the
user: an open piece that could be meant that way is never closed or mirrored on a guess."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from . import mesh_copy, mesh_faces, obj_file as of

STEPS = 2                      # halvings of a cage: the patches go through the points of the smooth surface itself, more adds only poles
ENOUGH = 20_000                # cells of one piece: above that a coarser grid is looked for inside the mesh
MOST_CELLS = 60_000            # finer grids than that are not tried when the coarse one gives folds
UNITS = {**of.UNITS, "ft": 304.8}


@dataclass
class Plan:
    """One piece and what will be done with it."""
    piece: of.Piece
    did: list[str]
    question: str | None = None
    hint: str | None = None


def check_path(path: str) -> Path:
    p = Path(path)
    if p.suffix.lower() != ".obj":
        raise ValueError(f"import_mesh reads .obj files, not '{p.suffix}'. Blender: File > Export > Wavefront (.obj). Other files: open_3d_file.")
    if not p.is_file():
        raise ValueError(f"no such file: {path}")
    return p


def factor_of(size: Any, file_units: str | None) -> tuple[str, float, bool]:
    """(unit, mm per unit, guessed). Without a unit only when a single one gives a sensible size."""
    if file_units is not None:
        if file_units not in UNITS:
            raise ValueError(f"file_units is one of {', '.join(UNITS)}")
        return file_units, UNITS[file_units], False
    fits = of.guess_units(size)
    if len(fits) != 1:
        numbers = " x ".join(f"{float(x):.4g}" for x in size)
        hint = "; ".join(f"{g['unit']}: longest side {g['longest_mm']:g} mm = {g['longest_mm'] / 25.4:.4g} in" for g in fits) or "none gives a usual size"
        raise ValueError(f"the file doesn't say its unit and its size ({numbers}) fits several: give file_units ({hint}). Blender writes m by default.")
    return fits[0]["unit"], fits[0]["factor"], True


def plan_piece(p: of.Piece, mirror: list[str] | None, smooth: bool | None) -> Plan:
    """mirror: None = halves and quarters that are certain are mirrored; a list = both_sides() did it. smooth: None = only a certain cage."""
    did: list[str] = []
    if mirror is None:
        m = of.mirror_planes(p)
        if m["ambiguous"] and any(x["at"] == 0 for x in m["planes"]):
            return Plan(p, did, f'{m["why"]}. Mirror it (mirror=["x"], ...) or take it as it is (mirror=[])?')
        if m["planes"] and not m["ambiguous"]:
            p = of.mirrored(p, m["planes"])
            did.append(_at(m["planes"]))
    if not p.closed:
        try:
            mesh_copy.capped(of.triangles(p))
        except ValueError:
            return Plan(p, did, f"{p.state}: no solid can be made of it. Give it a thickness in the modeling program (Blender: Solidify) or close it.")
        if mirror is None:
            return Plan(p, did, f"{p.state}. mirror=[] closes it with a flat end.")
    c = of.coarse_or_dense(p)
    cage = c["kind"] == "cage" and smooth is not True and not machined(p)
    if smooth or (smooth is None and cage and c["sure"]):
        p = of.smoothed(p, STEPS)
        did.append("a coarse cage, smoothed as its subdivision surface")
    elif cage:
        did.append("taken as it is, with sharp edges" + ("" if smooth is False else "; smooth=true if it is a cage for a soft body"))
    return Plan(p, did)


def _at(planes: list[dict]) -> str:
    return "mirrored at " + " and ".join(f"{x['axis']} = {x['at']:g} mm" for x in planes)


def both_sides(pieces: list[of.Piece], axes: list[str]) -> list[tuple[of.Piece, list[str]]]:
    """Every piece with its other side at the planes the user named: one that opens or ends in a plane becomes one whole piece, one that stands
    beside it gets a mirrored copy, one that lies on both sides or has its twin in the file already stays."""
    out: list[tuple[of.Piece, list[str]]] = []
    for p in pieces:                                         # open halves and quarters: all planes at once, for a rounded corner
        planes = [x for x in of.mirror_planes(p)["planes"] if x["axis"] in axes]
        try:
            out.append((of.mirrored(p, planes), [_at(planes)]) if planes else (p, []))
        except ValueError:
            out.append((p, []))
    for axis in axes:
        k, row, gone = of.AXES.index(axis), [], set()
        for i, (p, did) in enumerate(out):
            if i in gone:
                continue
            lo, hi = _box(p)
            tol = 1e-4 * float((hi - lo).max())
            if lo[k] < -tol and hi[k] > tol:
                row.append((p, did))
                continue
            twin = next((j for j, (q, _) in enumerate(out) if j != i and j not in gone and _twins(p, q, k, tol)), None)
            plane = {"axis": axis, "at": 0.0}
            try:
                row.append((of.mirrored(p, [plane]), did + [_at([plane])]))
                if twin is not None:
                    gone.add(twin)
                    row = [x for x in row if x[0] is not out[twin][0]]
            except ValueError:                               # it doesn't end in the plane
                there = None if twin is not None else next((q.name for j, (q, _) in enumerate(out) if j != i and _covers(p, q, k)), None)
                row.append((p, did + ([f"not copied to the other side of {axis} = 0: {there} stands there"] if there else [])))
                if twin is None and there is None:
                    row.append((_image(p, k), did + [f"the mirrored copy of {p.name} at {axis} = 0"]))
        out = row
    return out


def _box(p: of.Piece) -> tuple[np.ndarray, np.ndarray]:
    used = p.points[p.corners]
    return used.min(0), used.max(0)


def _twins(p: of.Piece, q: of.Piece, k: int, tol: float) -> bool:
    """q is the mirror image of p, as far as size, place and number of faces tell."""
    if p.faces != q.faces:
        return False
    (a, b), (c, d) = _box(p), _box(q)
    a, b = a.copy(), b.copy()
    a[k], b[k] = -b[k], -a[k]
    return bool(np.abs(a - c).max() < 10 * tol and np.abs(b - d).max() < 10 * tol)


def _covers(p: of.Piece, q: of.Piece, k: int) -> bool:
    """q fills at least half of the box that the mirror image of p would take."""
    (a, b), (c, d) = _box(p), _box(q)
    a, b = a.copy(), b.copy()
    a[k], b[k] = -b[k], -a[k]
    both = np.minimum(b, d) - np.maximum(a, c)
    return bool((both > 0).all() and both.prod() > 0.5 * max((b - a).prod(), (d - c).prod()))


def _image(p: of.Piece, k: int) -> of.Piece:
    """The mirror image beside the original, faces turned back outwards."""
    points = p.points.copy()
    points[:, k] *= -1
    corners = np.concatenate([p.corners[a:b][::-1] for a, b in zip(p.start[:-1], p.start[1:])])
    return replace(p, name=p.name + (" " if " MIRRORED " in p.name else " MIRRORED ") + of.AXES[k].upper(), points=points, corners=corners, open_edges=p.open_edges[:, ::-1],
                   rims=[x[::-1] for x in p.rims])


def hints(plans: list[Plan]) -> None:
    """Two closed halves that touch in x = 0 or y = 0 stay two bodies unless the user says otherwise."""
    for i, a in enumerate(plans):
        for b in plans[i + 1:]:
            for k in (0, 1):
                lo, hi = _box(a.piece)
                tol = 1e-4 * float((hi - lo).max())
                if min(abs(lo[k]), abs(hi[k])) <= tol and _twins(a.piece, b.piece, k, tol):
                    a.hint = b.hint = f'{a.piece.name} and {b.piece.name} touch in {of.AXES[k]} = 0: mirror=["{of.AXES[k]}"] makes one body of them'


def machined(p: of.Piece) -> bool:
    """Every face fits a plane, cylinder or cone: a sawn or turned part, however few cells it has."""
    if not p.closed:
        return False
    try:
        plan = mesh_faces.plan_mesh(of.triangles(p), p.name)
    except ValueError:
        return False
    return bool(plan["steps"]) and not plan["missing"]


def levels(p: of.Piece) -> list[of.Piece]:
    """The mesh to build from, then finer ones for when that one gives folded surfaces. A mesh smoothed far more than needed has its coarser
    grids inside: they give fewer and lighter surfaces, the proof is still made with the whole mesh."""
    out = [p]
    while out[-1].faces > ENOUGH and (less := of.coarser(out[-1])) is not None:
        out.append(less)
    return [x for x in out[::-1] if x is out[-1] or x.faces <= MOST_CELLS]


def moved(plans: list[Plan], origin: str) -> None:
    """All pieces of the file together to the origin, so that a later call for the rest lands beside them."""
    if origin != "keep":
        for plan, piece in zip(plans, of.placed([x.piece for x in plans], origin=origin)):
            plan.piece = piece


def read_plans(path: str, file_units: str | None, up: str, mirror: list[str] | None, smooth: bool | None, origin: str) -> dict:
    """{"unit", "guessed", "plans"}; every piece of the file, mm, z up."""
    if mirror is not None and any(a not in of.AXES for a in mirror):
        raise ValueError('mirror is a list of axes, e.g. ["x"], or [] for none')
    mesh = of.read_obj(check_path(path))
    used = mesh.points[np.unique(mesh.corners)]
    unit, factor, guessed = factor_of(np.ptp(used, axis=0), file_units)
    found = of.pieces(of.placed(mesh, up, factor))
    plans = []
    for p, did in both_sides(found, mirror) if mirror else [(p, []) for p in found]:
        plans.append(plan_piece(p, mirror, smooth))
        plans[-1].did[:0] = did
    if mirror is None:
        hints(plans)
    moved(plans, origin)
    return {"unit": unit, "guessed": guessed, "plans": plans}


def row(plan: Plan, f: float) -> dict:
    """The piece in a list, sizes in the caller's unit."""
    p = plan.piece
    lo, hi = p.points[p.corners].min(0) / f, p.points[p.corners].max(0) / f
    return {"piece": p.name, "size": [round(float(b - a), 3) for a, b in zip(lo, hi)], "at": [round(float(a), 3) for a in lo], "faces": p.faces,
            "closed": p.closed, "state": p.state, **({"done": plan.did} if plan.did else {}), **({"question": plan.question} if plan.question else {}),
            **({"hint": plan.hint} if plan.hint else {})}


def chosen(plans: list[Plan], pieces: list[str] | None, names: list[str] | None) -> list[tuple[Plan, str]]:
    """The pieces to build with the names of their bodies."""
    by = {x.piece.name.lower(): x for x in plans}
    if pieces:
        bad = [n for n in pieces if n.lower() not in by]
        if bad:
            raise ValueError(f"no piece named {bad} in the file. Pieces: {[x.piece.name for x in plans]}")
        plans = [by[n.lower()] for n in pieces]
    if names and len(names) != len(plans):
        raise ValueError(f"names needs {len(plans)} entries, one per piece")
    return list(zip(plans, names or [x.piece.name for x in plans]))
