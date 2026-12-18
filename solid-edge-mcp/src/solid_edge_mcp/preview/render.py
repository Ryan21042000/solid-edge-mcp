"""Build sketch picture: the simulated bodies as a wireframe (3D view + front and right views), one PNG."""
from __future__ import annotations

import math
import time
from collections import Counter
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw

from ..core.paths import DATA_DIR
from ..trace.overlay import _font
from .simulate import Sim, Solid, Vec, from_mm

SIZE = (1500, 900)
FRAME_3D = (0, 40, 900, 850)
FRAME_FRONT = (900, 40, 1500, 445)
FRAME_RIGHT = (900, 445, 1500, 850)
MARGIN = 0.08
BODY, CUT, GRID, TEXT, DIM = "#333333", "#dd2222", "#e4e4e4", "#222222", "#1f5fbf"
YAW, PITCH = math.radians(-30), math.radians(20)
PREVIEW_DIR = DATA_DIR / "previews"

Proj = Callable[[Vec], tuple[float, float]]   # model point -> (right, up) in model mm


def length_text(mm: float, units: str) -> str:
    """A length for the picture: inches to 1/16 (24 1/2"), mm to 0.1 (609.6 mm)."""
    if (units or "mm").lower() == "in":
        sixteenths = round(abs(mm) / 25.4 * 16)
        whole, rest = divmod(sixteenths, 16)
        sign = "-" if mm < 0 and sixteenths else ""
        frac = str(Fraction(rest, 16)) if rest else ""
        body = f"{whole} {frac}" if whole and frac else (frac or str(whole))
        return f'{sign}{body}"'
    v = round(mm, 1)
    return f"{v:g} mm" if v != int(v) else f"{int(v)} mm"


def _iso(p: Vec) -> tuple[float, float]:
    x = p[0] * math.cos(YAW) - p[1] * math.sin(YAW)
    y = p[0] * math.sin(YAW) + p[1] * math.cos(YAW)
    return x, p[2] * math.cos(PITCH) + y * math.sin(PITCH)


def _front(p: Vec) -> tuple[float, float]:
    return p[0], p[2]


def _right(p: Vec) -> tuple[float, float]:
    return p[1], p[2]


def _edges(s: Solid) -> list[tuple[Vec, Vec]]:
    """Both end loops + side lines (every corner of a polygon; 4 lines on a round outline)."""
    top = [(p[0] + s.vec[0], p[1] + s.vec[1], p[2] + s.vec[2]) for p in s.loop]
    n = len(s.loop)
    out = [(s.loop[i], s.loop[(i + 1) % n]) for i in range(n)] + [(top[i], top[(i + 1) % n]) for i in range(n)]
    sides = range(n) if n <= 8 else [round(k * n / 4) % n for k in range(4)]
    return out + [(s.loop[i], top[i]) for i in sides]


class _View:
    """Fits projected points into a frame (same scale on both axes)."""

    def __init__(self, frame: tuple[int, int, int, int], proj: Proj, pts: list[Vec]):
        self.frame, self.proj = frame, proj
        xy = [proj(p) for p in pts] or [(0.0, 0.0)]
        self.lo = (min(q[0] for q in xy), min(q[1] for q in xy))
        self.hi = (max(q[0] for q in xy), max(q[1] for q in xy))
        fw, fh = frame[2] - frame[0], frame[3] - frame[1]
        span = (max(self.hi[0] - self.lo[0], 1e-6), max(self.hi[1] - self.lo[1], 1e-6))
        self.k = min(fw * (1 - 2 * MARGIN) / span[0], fh * (1 - 2 * MARGIN) / span[1])
        self.cx = frame[0] + fw / 2 - (self.lo[0] + self.hi[0]) / 2 * self.k
        self.cy = frame[1] + fh / 2 + (self.lo[1] + self.hi[1]) / 2 * self.k

    def px(self, right: float, up: float) -> tuple[float, float]:
        return self.cx + right * self.k, self.cy - up * self.k

    def pt(self, p: Vec) -> tuple[float, float]:
        return self.px(*self.proj(p))


def _dashed(dr: ImageDraw.ImageDraw, a, b, fill: str, width: int = 2, on: float = 8, off: float = 6) -> None:
    length = math.dist(a, b)
    if length == 0:
        return
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    t = 0.0
    while t < length:
        e = min(t + on, length)
        dr.line([(a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e)], fill=fill, width=width)
        t = e + off


GRID_IN = (1, 2, 6, 12, 24, 48, 96, 192)                      # inches
GRID_MM = (25, 50, 100, 200, 500, 1000, 2000, 5000)           # mm


def _grid_steps(k: float, units: str) -> tuple[float, float]:
    """(line step, label step) in mm for k px per mm: lines >= 6 px apart, labels >= 40 px and >= 4 lines."""
    steps = [v * 25.4 for v in GRID_IN] if units == "in" else [float(v) for v in GRID_MM]
    line = next((v for v in steps if v * k >= 6), steps[-1])
    label = next((v for v in steps if v >= 4 * line - 1e-9 and v * k >= 40 and abs(v / line - round(v / line)) < 1e-9),
                 steps[-1])
    return line, label


def _grid(dr: ImageDraw.ImageDraw, v: _View, units: str, font) -> None:
    step, label = _grid_steps(v.k, units)
    x0, y0, x1, y1 = v.frame
    # model range covered by the frame
    r_lo, r_hi = (x0 - v.cx) / v.k, (x1 - v.cx) / v.k
    u_lo, u_hi = (v.cy - y1) / v.k, (v.cy - y0) / v.k
    for lo, hi, vertical in ((r_lo, r_hi, True), (u_lo, u_hi, False)):
        i = math.ceil(lo / step)
        while i * step <= hi:
            m = i * step
            if vertical:
                x = v.px(m, 0)[0]
                dr.line([(x, y0 + 2), (x, y1 - 2)], fill=GRID, width=1)
            else:
                y = v.px(0, m)[1]
                dr.line([(x0 + 2, y), (x1 - 2, y)], fill=GRID, width=1)
            if abs(m / label - round(m / label)) < 1e-6 and (x > x0 + 60 if vertical else y > y0 + 30):
                text = f"{from_mm(m, units):g}"
                if vertical:
                    dr.text((x + 2, y0 + 18), text, fill="#999999", font=font)
                else:
                    dr.text((x0 + 4, y - 12), text, fill="#999999", font=font)
            i += 1


def _arrow(dr, tip, back, color) -> None:
    dx, dy = back[0] - tip[0], back[1] - tip[1]
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n * 9, dy / n * 9
    dr.polygon([tip, (tip[0] + ux - uy * 0.4, tip[1] + uy + ux * 0.4),
                (tip[0] + ux + uy * 0.4, tip[1] + uy - ux * 0.4)], fill=color)


def _dim(dr, a, b, text: str, font, vertical: bool) -> None:
    dr.line([a, b], fill=DIM, width=1)
    _arrow(dr, a, b, DIM)
    _arrow(dr, b, a, DIM)
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    w = dr.textlength(text, font=font)
    if vertical:
        box = (mx - w - 8, my - 9, mx - 2, my + 9)
        dr.rectangle(box, fill="white")
        dr.text((box[0] + 2, my - 8), text, fill=DIM, font=font)
    else:
        box = (mx - w / 2 - 3, my - 9, mx + w / 2 + 3, my + 9)
        dr.rectangle(box, fill="white")
        dr.text((box[0] + 3, my - 8), text, fill=DIM, font=font)


def _draw_solids(dr, v: _View, solids: list[Solid]) -> None:
    for s in solids:
        for a, b in _edges(s):
            if s.cut:
                _dashed(dr, v.pt(a), v.pt(b), CUT)
            else:
                dr.line([v.pt(a), v.pt(b)], fill=BODY, width=2)


def _overlaps(r, placed) -> bool:
    return any(r[0] < q[2] and q[0] < r[2] and r[1] < q[3] and q[1] < r[3] for q in placed)


def prune(folder: Path, days: int = 14) -> int:
    """Delete pictures older than `days` in `folder`; returns how many went."""
    cutoff = time.time() - days * 86400
    gone = 0
    for p in [*Path(folder).glob("*.png"), *Path(folder).glob("*.html")]:
        try:
            if p.stat().st_mtime < cutoff:
                p.unlink()
                gone += 1
        except OSError:
            pass
    return gone


def render(sim: Sim, units: str, out_dir: Path | None = None, title: str = "") -> tuple[Path, dict]:
    """Draw the simulated bodies; returns (png path, summary with every size in `units`)."""
    units = (units or "mm").lower()
    boxes = {n: b.box() for n, b in sim.bodies.items()}
    boxes = {n: bx for n, bx in boxes.items() if bx is not None}
    solids = [s for n, b in sim.bodies.items() if n in boxes for s in b.solids]
    cuts = [c for n, c in sim.cuts if n in boxes]
    pts = [p for s in solids + cuts for p in s.points()]
    overall_box = None
    if boxes:
        overall_box = tuple(min(bx[i] for bx in boxes.values()) for i in range(3)) + \
                      tuple(max(bx[3 + i] for bx in boxes.values()) for i in range(3))

    img = Image.new("RGB", SIZE, "white")
    dr = ImageDraw.Draw(img)
    f_small, f_text, f_title = _font(12), _font(15), _font(20)
    dr.text((16, 10), title or "Build sketch (nothing built yet)", fill=TEXT, font=f_title)
    for frame, name in ((FRAME_FRONT, "FRONT"), (FRAME_RIGHT, "RIGHT")):
        dr.rectangle(frame, outline="#cccccc")
        dr.text((frame[0] + 8, frame[1] + 4), name, fill="#777777", font=f_small)

    if pts:

        v3 = _View(FRAME_3D, _iso, pts)
        vf = _View(FRAME_FRONT, _front, pts)
        vr = _View(FRAME_RIGHT, _right, pts)
        for v in (vf, vr):
            _grid(dr, v, units, f_small)
        for v in (v3, vf, vr):
            _draw_solids(dr, v, solids + cuts)
        lo, hi = overall_box[:3], overall_box[3:]
        # overall sizes: W under the front view, H left of it, D under the right view
        y = vf.px(0, lo[2])[1] + 22
        _dim(dr, (vf.px(lo[0], 0)[0], y), (vf.px(hi[0], 0)[0], y), length_text(hi[0] - lo[0], units), f_text, False)
        x = vf.px(lo[0], 0)[0] - 22
        _dim(dr, (x, vf.px(0, lo[2])[1]), (x, vf.px(0, hi[2])[1]), length_text(hi[2] - lo[2], units), f_text, True)
        y = vr.px(0, lo[2])[1] + 22
        _dim(dr, (vr.px(lo[1], 0)[0], y), (vr.px(hi[1], 0)[0], y), length_text(hi[1] - lo[1], units), f_text, False)
        placed: list[tuple[float, float, float, float]] = []
        for name, bx in boxes.items():
            c = v3.pt(((bx[0] + bx[3]) / 2, (bx[1] + bx[4]) / 2, (bx[2] + bx[5]) / 2))
            w = dr.textlength(name, font=f_small)
            r = (c[0] - w / 2 - 3, c[1] - 8, c[0] + w / 2 + 3, c[1] + 8)
            if _overlaps(r, placed):
                continue
            placed.append(r)
            dr.rectangle(r, fill="#fff7d6", outline="#c9b26b")
            dr.text((r[0] + 3, r[1] + 1), name, fill=TEXT, font=f_small)
    else:
        dr.text((FRAME_3D[0] + 40, (FRAME_3D[1] + FRAME_3D[3]) // 2), "Nothing to draw", fill="#999999",
                font=f_title)

    # bottom line
    def plural(n: int, one: str, many: str) -> str:
        return f"{n} {one if n == 1 else many}"
    parts = [plural(len(boxes), "body", "bodies")]
    if overall_box:
        dims = [length_text(overall_box[3 + i] - overall_box[i], units) for i in range(3)]
        parts.append(" x ".join(dims) + " (W x D x H)")
    if sim.not_drawn:
        counts = Counter(d["tool"] for d in sim.not_drawn)
        parts.append(plural(len(sim.not_drawn), "step", "steps") + " not drawn: " +
                     ", ".join(f"{t} x{c}" if c > 1 else t for t, c in counts.most_common()))
    if cuts:
        parts.append("cuts dashed red")
    dr.line([(0, 856), (SIZE[0], 856)], fill="#dddddd")
    dr.text((16, 866), "   |   ".join(parts), fill=TEXT, font=f_text)

    folder = Path(out_dir) if out_dir else PREVIEW_DIR
    folder.mkdir(parents=True, exist_ok=True)
    prune(folder)
    path = folder / f"build_sketch_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
    img.save(path)

    def conv(v: float) -> float:
        return round(from_mm(v, units), 4)
    summary = {
        "bodies": {n: [conv(v) for v in bx] for n, bx in boxes.items()},
        "overall": [conv(overall_box[3 + i] - overall_box[i]) for i in range(3)] if overall_box else None,
        "drawn_steps": sim.drawn,
        "not_drawn": sim.not_drawn,
        "picture": str(path),
    }
    return path, summary
