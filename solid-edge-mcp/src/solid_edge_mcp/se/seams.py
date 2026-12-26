"""add_seam: a sewn line on a soft body, laid on its surface and cut in as a fine round groove, or filled with a cord (piping).

The line is worked out on the body's triangles (numpy only, mm): a place every STEP mm along it, moved onto the surface and evened out; a smooth
curve through some of them carries the round tool. [LIVE 2026-12-26] Solid Edge cuts a whole ring in one go: 5.6 m across 40 faces in 0.6 s (G106)."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import bars, booleans, design, mesh_copy, part, section, shape_copy, shape_read, spine

STEP = 3.0                  # mm from one place on the line to the next
FAR = 90.0                  # mm between two points of the curve, at most
TURN = 0.3                  # rad the line may turn between two points of the curve
MISS = 0.1                  # of the line's width: how far the curve may leave the surface between its points
SAG = 0.05                  # mm between the triangles and the body: much fewer than for a copy, and a groove is rarely finer
DIP = 0.1                   # mm a place may lie deeper than its neighbours
JOIN = 0.2                  # mm between the ends of two pieces of one outline (Solid Edge's triangles don't meet corner to corner)
OFF = 15.0                  # mm a given point may lie off the body
WIDTH, APART = 2.0, 6.0     # mm, when nothing is given
HELPER = "SEAM TOOL"

Line = tuple[np.ndarray, bool]                               # places in order, closed (without the first place once more)


# ---- the line on the surface -----------------------------------------------------------
def _spaced(p: np.ndarray, closed: bool, step: float = STEP) -> np.ndarray:
    """The same line with a place every `step` mm."""
    q = np.concatenate([p, p[:1]]) if closed else p
    q = q[np.concatenate([[True], np.linalg.norm(np.diff(q, axis=0), axis=1) > 1e-9])]
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    at = np.linspace(0, s[-1], max(math.ceil(s[-1] / step), 8) + 1)
    out = np.stack([np.interp(at, s, q[:, k]) for k in range(3)], 1)
    return out[:-1] if closed else out


def _evened(x: np.ndarray, closed: bool, wide: float) -> np.ndarray:
    """Averaged along the line over about `wide` steps to each side. The ends of an open line stay."""
    r = min(math.ceil(3 * wide), len(x) - 1)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / wide) ** 2)
    if closed:
        y = np.take(x, np.arange(-r, len(x) + r), axis=0, mode="wrap")
    else:
        y = np.concatenate([2 * x[0] - x[r:0:-1], x, 2 * x[-1] - x[-2:-r - 2:-1]])
    return np.stack([np.convolve(c, k / k.sum(), "valid") for c in y.T], 1)


def _ways(p: np.ndarray, closed: bool) -> np.ndarray:
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0) if closed else np.gradient(p, axis=0)
    return d / np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]


def around(tris: np.ndarray, p: np.ndarray, reach: float) -> np.ndarray:
    """The triangles near a line: a cushion has 100,000 and more."""
    lo, hi = tris.min(1) - reach, tris.max(1) + reach
    near = np.zeros(len(tris), bool)
    for k in range(0, len(p), 40):
        q = p[k:k + 41]
        near |= ((lo <= q.max(0)) & (hi >= q.min(0))).all(1)
    return tris[near]


def _bridged(p: np.ndarray, place: np.ndarray, n: np.ndarray, closed: bool) -> np.ndarray:
    """The places on the surface without narrow dips: the line runs over a groove that crosses it (an earlier seam), not into it. A closing over
    five places (highest, then lowest of the heights over the evened line p) fills those; tight corners and wide hollows stay as they are."""
    h = np.einsum("ij,ij->i", place - p, n)
    k = np.arange(len(h))[:, None] + np.arange(-2, 3)
    k = k % len(h) if closed else np.clip(k, 0, len(h) - 1)
    fill = h[k].max(1)[k].min(1) - h
    return place + np.where(fill > DIP, fill, 0.0)[:, None] * n


def laid(points: np.ndarray, closed: bool, tris: np.ndarray, soft: float) -> tuple[np.ndarray, np.ndarray]:
    """The line moved onto the surface: (places, the surface's normals there). Its corners become round over about `soft` mm."""
    p = _spaced(np.asarray(points, float), closed)
    for _ in range(2):
        p = _spaced(_evened(mesh_copy.closest(p, tris)[0], closed, soft / STEP), closed)
    place, on = mesh_copy.closest(p, tris)
    t = tris[on]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n = _evened(n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None], closed, 2.0)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    return _bridged(p, place, n, closed), n


def beside(p: np.ndarray, n: np.ndarray, closed: bool, s: float, tris: np.ndarray, soft: float) -> np.ndarray:
    """The line `s` mm to the side of another one."""
    way = _ways(p, closed)
    q = p + s * np.cross(n, way)
    on = np.einsum("ij,ij->i", (np.roll(q, -1, 0) - q), way) > 0           # inside a corner tighter than s it would run back
    on[-1] |= not closed
    return laid(q[on], closed, tris, soft)[0]


def _chosen(p: np.ndarray, closed: bool, far: float, turn: float) -> np.ndarray:
    """Some of the places, closer together where the line bends. Never anything between two places: those lie on straight pieces, and the curve
    would get a kink at every place."""
    q = np.concatenate([p, p[:1]]) if closed else p
    way = _ways(p, closed)
    way = np.concatenate([way, way[:1]]) if closed else way
    m = np.linalg.norm(np.diff(q, axis=0), axis=1) / far + np.linalg.norm(np.diff(way, axis=0), axis=1) / turn
    m = np.concatenate([[0.0], np.cumsum(m)])
    at = np.interp(np.linspace(0, m[-1], max(math.ceil(m[-1]), 5 if closed else 3) + 1), m, np.arange(len(m)))
    at = np.unique(at.round().astype(int))
    return p[at[:-1] if closed else at].round(4)


def curve(p: np.ndarray, closed: bool, tris: np.ndarray, d: float) -> tuple[np.ndarray, float]:
    """(points for one smooth curve along the line, how far that curve leaves the surface between them)."""
    far, turn, best = FAR, TURN, None
    for _ in range(5):
        q = _chosen(p, closed, far, turn)
        on = spine.Path(q, closed)(np.linspace(0, 1, 2 * len(p)))[0]
        off = float(mesh_copy.distances(on, tris).max())
        if best is None or off < best[1]:
            best = q, off
        if off <= MISS * d:
            break
        far, turn = far / 1.5, turn / 1.5
    return best


def halved(p: np.ndarray, closed: bool, over: float) -> list[Line]:
    """The line in two open pieces that reach `over` mm into each other."""
    k, m = max(1, math.ceil(over / STEP)), len(p) // 2
    if closed:
        q = np.take(p, np.arange(len(p) + k + 1), axis=0, mode="wrap")
        return [(q[:m + k + 1], False), (q[m:], False)]
    return [(p[:m + k + 1], False), (p[m:], False)]


def rings(tris: np.ndarray, plane: Any, at: float, near: Any = None) -> list[Line]:
    """All around the body where a plane cuts it; near: only the outline closest to that point."""
    o, n, _, _ = section.frame(plane)
    v, f = section.weld(tris)
    found = [(p, c) for p, c in section.joined(section.cut(v, f, o + at * n, n), JOIN) if len(p) > 3 and _long(p, c) > 4 * STEP]
    if not found:
        d = (tris.reshape(-1, 3) - o) @ n
        raise ValueError(f"no cut there: along that direction the body runs from {d.min():.1f} to {d.max():.1f} mm.")
    if near is not None:
        found = [min(found, key=lambda x: float(np.linalg.norm(x[0] - near, axis=1).min()))]
    return found


# ---- Solid Edge --------------------------------------------------------------------------
def _tube(doc: Any, name: str, p: np.ndarray, closed: bool, d: float) -> None:
    """A round bar along a smooth curve. Its exact volume would take ten times as long as the bar itself; the quick one is about 1 % off."""
    path = np.concatenate([p, p[:1]]) if closed else p
    pl = bars._plan(path.tolist(), d, None, "round", 0.0, True, 0.0, None, "square", 0.0, 1.0)
    want = bars._build(doc, name, pl, 0.0, [e["more"] for e in pl["ends"]])
    have = part.body_volume(part._model_named(doc, name).Body) * 1e9
    if want and abs(have - want) > 0.05 * want:
        raise RuntimeError(f"the tool along the line came out with {have:.0f} mm3 instead of {want:.0f}")


def _faces(doc: Any, name: str) -> int:
    return part._model_named(doc, name).Body.Faces(1).Count


def _cut(doc: Any, body: str, tools: list[str]) -> bool:
    """The tools out of the body in one go; False = Solid Edge won't, and nothing is changed."""
    m, before = part._model_named(doc, body), _faces(doc, body)
    try:
        m.Subtracts.Add(1, [m.Body], len(tools), [part._model_named(doc, t).Body for t in tools], [0] * len(tools),
                        booleans.SUBTRACT_BODY_TOOL, 0)
    except Exception:  # noqa: BLE001 - E_FAIL: the caller tries it in pieces
        return False
    return _faces(doc, body) != before


def _grooves(doc: Any, body: str, lines: list[Line], d: float, tris: np.ndarray) -> list[str]:
    """Cuts every line in. Returns what Solid Edge refused."""
    made = []

    def tool(p: np.ndarray, closed: bool) -> str:
        made.append(f"{HELPER} {len(made) + 1}")
        _tube(doc, made[-1], curve(p, closed, tris, d)[0], closed, d)
        return made[-1]
    lost = []
    try:
        first = [tool(p, c) for p, c in lines]
        if not _cut(doc, body, first):
            for name, (p, c) in zip(first, lines):
                if len(first) > 1 and _cut(doc, body, [name]):
                    continue
                for q, _ in halved(p, c, 2 * d):
                    if not _cut(doc, body, [tool(q, False)]):
                        lost.append(f"the line near {q[len(q) // 2].round(1).tolist()} (mm)")
    finally:
        _drop(doc, made)
    return lost


def _drop(doc: Any, names: list[str]) -> None:
    """Away with the tools, all at once: one by one takes 5 s each."""
    names = [n for n in names if n in shape_copy.bodies(doc)]
    try:
        design._delete_entities(doc, [part._model_named(doc, n).Body for n in names])
    except Exception:  # noqa: BLE001
        shape_copy.remove(doc, names)


def _asked(path: Any, plane: Any, at: Any, near: Any, f: float) -> tuple[Any, Any]:
    if (path is None) == (plane is None and at is None):
        raise ValueError("say where the seam runs: plane + at (all around the body there), or path = points along it.")
    if path is None:
        if plane is None or at is None:
            raise ValueError("plane and at go together: plane='top', at=the height.")
        if isinstance(plane, dict) and isinstance(plane.get("point"), list):
            plane = {**plane, "point": [float(c) * f for c in plane["point"]]}
        return None, (plane, float(at) * f, None if near is None else np.array([float(c) * f for c in near]))
    p = np.array(path, float) * f
    if p.ndim != 2 or p.shape[1] != 3 or len(p) < 2 or not np.isfinite(p).all():
        raise ValueError("path: 2 or more points [x, y, z] along the seam.")
    closed = len(p) > 3 and float(np.linalg.norm(p[0] - p[-1])) < 0.05
    return (p[:-1] if closed else p, closed), None


def add_seam(doc: Any, body: str, path: Any = None, plane: Any = None, at: float | None = None, near: Any = None, width: float | None = None,
             rows: int = 1, apart: float | None = None, cord: float | None = None, cord_name: str | None = None, units: str = "mm") -> dict:
    f = design._factor(units)
    d = WIDTH if width is None else float(width) * f
    c = 0.0 if cord is None else float(cord) * f
    gap = APART if apart is None else float(apart) * f
    given, cut = _asked(path, plane, at, near, f)
    if not (0 < d < math.inf and 0 <= c < math.inf):
        raise ValueError("width and cord must be sizes above 0.")
    if not 1 <= int(rows) <= 5:
        raise ValueError("rows: 1 to 5 lines side by side.")
    if c and rows != 1:
        raise ValueError("a cord lies in a single line: rows=1.")
    if rows > 1 and gap <= d:
        raise ValueError(f"apart must be more than the width of a line ({d / f:.4g}).")
    part._require_sync(doc)
    name, b = shape_read.find_body(doc, body)
    if c:
        cord_name = bars._new_name(doc, cord_name or f"{name} CORD")
    tris = mesh_copy.triangles(b, SAG)
    if given:
        off = mesh_copy.distances(given[0], tris)
        if off.max() > OFF:
            k = int(off.argmax())
            raise ValueError(f"path: point {k + 1} lies {off[k] / f:.4g} {units} from the body '{name}'; give points on its surface.")
    before, soft = design._all_boxes(doc), max(2 * (c or d), STEP)
    found = [given] if given else rings(tris, *cut)
    lines = []
    for p, closed in found:
        on = mesh_copy.closest(_spaced(p, closed), tris)[0]
        tris = around(tris, on, rows * gap + 10) if len(found) == 1 else tris
        on, n = laid(on, closed, tris, soft)
        lines += [(on if rows == 1 else beside(on, n, closed, (k - (rows - 1) / 2) * gap, tris, soft), closed) for k in range(rows)]
    problems, names = [], []
    if c:
        names = [cord_name if len(lines) == 1 else f"{cord_name} {k}" for k in range(1, len(lines) + 1)]
        for n, (p, closed) in zip(names, lines):
            _tube(doc, n, curve(p, closed, tris, c)[0], closed, c)
        if not _cut(doc, name, names):
            problems.append("Solid Edge didn't cut the cord's bed into the body: the cord overlaps it by half its thickness")
    else:
        problems += [f"not cut: {x}" for x in _grooves(doc, name, lines, d, tris)]
    after = design._all_boxes(doc)
    problems += [f"changed: {x}" for x in before if x != name and (x not in after or abs(before[x][2] - after[x][2]) > 0.5 + 1e-6 * before[x][2])]
    out = {"document": doc.FullName, "body": name, "units": units,
           "lines": [{"length": round(_long(p, closed) / f, 2), "all_around": closed} for p, closed in lines], "faces": _faces(doc, name)}
    if c:
        out["cords"] = names
    else:
        out["width"] = round(d / f, 4)
    out["check"] = "LOOK" if problems else "ok"
    if problems:
        out["problems"] = problems
    return out


def _long(p: np.ndarray, closed: bool) -> float:
    q = np.concatenate([p, p[:1]]) if closed else p
    return float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
