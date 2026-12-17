"""Pictures: the trace drawn over the drawing, and preview grids in page fractions."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .load import Region

MAX_SIDE = 1600
_STEPS = (0.005, 0.01, 0.02, 0.025, 0.05, 0.1)


def traces_dir(out_dir: str | Path | None = None) -> Path:
    if out_dir is None:
        from ..core.safety import DEFAULT_SCRATCH
        out_dir = DEFAULT_SCRATCH / "traces"
    p = Path(out_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _name(kind: str) -> str:
    return f"{kind}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]}.png"


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                         # Pillow without FreeType sizes
        return ImageFont.load_default()


def save_overlay(region: Region, curve_px: np.ndarray, points_px: np.ndarray, bridge_px: np.ndarray | None = None,
                 out_dir: str | Path | None = None) -> Path:
    """The region with the trace (red), the points (blue) and a bridged hidden stretch (magenta)."""
    img = Image.fromarray(region.rgb).convert("RGB")
    h, w = region.rgb.shape[:2]
    f = min(1.0, MAX_SIDE / max(w, h))
    if f < 1:
        img = img.resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS)
    dr = ImageDraw.Draw(img)
    line = [(float(x) * f, float(y) * f) for x, y in curve_px]
    dr.line(line + [line[0]], fill=(255, 0, 0), width=2)
    if bridge_px is not None:
        dr.line([(float(x) * f, float(y) * f) for x, y in bridge_px], fill=(220, 0, 220), width=1)
    for x, y in points_px:
        x, y = float(x) * f, float(y) * f
        dr.ellipse((x - 4, y - 4, x + 4, y + 4), outline=(0, 0, 255), width=2)
    path = traces_dir(out_dir) / _name("trace")
    img.save(path)
    return path


def save_preview(region: Region, zoom: bool, out_dir: str | Path | None = None) -> tuple[Path, float]:
    """The page (10 % grid) or a zoomed region (finer grid); labels are page fractions. -> (path, grid step)."""
    img = Image.fromarray(region.rgb).convert("RGBA")
    w, h = img.size
    l, t, r, b = region.fracs
    span = max(r - l, b - t)
    step = 0.1 if not zoom else next((s for s in _STEPS if span / s <= 14), 0.1)
    grid = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(grid)
    font = _font(18 if not zoom else 16)
    nd = 1 if step >= 0.1 else (2 if step >= 0.01 else 3)

    def frac_to_px(fx: float, fy: float) -> tuple[float, float]:
        return fx * region.page_px[0] - region.origin[0], fy * region.page_px[1] - region.origin[1]

    def ticks(lo: float, hi: float) -> list[float]:
        k0, k1 = int(np.ceil(lo / step - 1e-9)), int(np.floor(hi / step + 1e-9))
        return [round(k * step, 6) for k in range(k0, k1 + 1) if 0 < k * step < 1 or zoom]

    for fx in ticks(l, r):
        x, _ = frac_to_px(fx, 0)
        dr.line([(x, 0), (x, h)], fill=(255, 0, 0, 110), width=1)
        txt = f"{fx:.{nd}f}"
        dr.rectangle((x + 2, 2, x + 6 + 10 * len(txt), 22), fill=(255, 255, 255, 220))
        dr.text((x + 4, 3), txt, fill=(200, 0, 0, 255), font=font)
    for fy in ticks(t, b):
        _, y = frac_to_px(0, fy)
        dr.line([(0, y), (w, y)], fill=(255, 0, 0, 110), width=1)
        txt = f"{fy:.{nd}f}"
        dr.rectangle((2, y + 2, 6 + 10 * len(txt), y + 22), fill=(255, 255, 255, 220))
        dr.text((4, y + 3), txt, fill=(200, 0, 0, 255), font=font)
    out = Image.alpha_composite(img, grid).convert("RGB")
    path = traces_dir(out_dir) / _name("preview")
    out.save(path)
    return path, step
