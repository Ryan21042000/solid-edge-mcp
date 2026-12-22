"""Load a region of a PDF page (vector or scanned) or an image as RGB pixels.

Coordinates given by the caller are FRACTIONS (0-1) of the page as displayed (PDF rotation applied), top-left
origin. A PDF is rendered for the region only (pypdfium2 crop, applied after rotation)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from ..pdf import LOCK
from . import TraceError

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
DEFAULT_DPI = 300.0
MAX_PX = 12e6          # region pixel cap: the dpi is lowered to stay under it


@dataclass
class Region:
    rgb: np.ndarray                         # (h, w, 3) uint8
    origin: tuple[float, float]             # region top-left in full-page pixels
    page_px: tuple[float, float]            # full page size in pixels (at `dpi`)
    dpi: float | None                       # pixels per paper inch (None for an image)
    page_count: int
    page_size_in: tuple[float, float] | None
    fracs: tuple[float, float, float, float]

    def to_px(self, frac: list[float] | tuple[float, float]) -> np.ndarray:
        """Page fraction [x, y] -> region pixel (x, y)."""
        return np.array([float(frac[0]) * self.page_px[0] - self.origin[0],
                         float(frac[1]) * self.page_px[1] - self.origin[1]])


def check_fracs(region: list[float] | None) -> tuple[float, float, float, float]:
    if region is None:
        return (0.0, 0.0, 1.0, 1.0)
    try:
        l, t, r, b = (float(v) for v in region)
    except (TypeError, ValueError):
        raise TraceError("region must be [left, top, right, bottom] page fractions (0-1).") from None
    if not (0 <= l < r <= 1 and 0 <= t < b <= 1):
        raise TraceError("region must be [left, top, right, bottom] page fractions (0-1) with left < right and "
                         "top < bottom.")
    return (l, t, r, b)


def _source(source: str) -> Path:
    p = Path(source)
    if not p.is_file():
        raise TraceError(f"File not found: {source}")
    ext = p.suffix.lower()
    if ext != ".pdf" and ext not in IMAGE_TYPES:
        raise TraceError(f"Unsupported file type {ext!r}: give a PDF or a PNG / JPG image.")
    return p


def _pdf_page(path: Path, page: int):
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(str(path))
    except Exception as e:  # noqa: BLE001
        raise TraceError(f"Can't open the PDF {path.name}: {e}") from None
    n = len(doc)
    if not 1 <= page <= n:
        raise TraceError(f"Page {page} does not exist: {path.name} has {n} page(s).")
    return doc, doc[page - 1], n


def load_region(source: str, page: int = 1, region: list[float] | None = None, dpi: float = DEFAULT_DPI,
                max_px: float = MAX_PX) -> Region:
    """The region's pixels. PDF: rendered at `dpi` (lowered so the region stays under max_px)."""
    path = _source(source)
    fr = check_fracs(region)
    l, t, r, b = fr
    if path.suffix.lower() == ".pdf":
        with LOCK:                              # PDFium is not thread-safe
            doc, pg, n = _pdf_page(path, page)
            try:
                w_pt, h_pt = pg.get_size()      # displayed size (rotation applied)
                area = (r - l) * w_pt * (b - t) * h_pt * (dpi / 72) ** 2
                if area > max_px:
                    dpi = dpi * math.sqrt(max_px / area)
                s = dpi / 72
                crop = (l * w_pt, (1 - b) * h_pt, (1 - r) * w_pt, t * h_pt)
                img = pg.render(scale=s, crop=crop).to_pil().convert("RGB")
            finally:
                doc.close()
        return Region(np.asarray(img), (l * w_pt * s, t * h_pt * s), (w_pt * s, h_pt * s), dpi, n,
                      (w_pt / 72, h_pt / 72), fr)
    if page != 1:
        raise TraceError(f"Page {page} does not exist: an image has 1 page.")
    with Image.open(path) as im:
        img = im.convert("RGB")
    W, H = img.size
    box = (int(round(l * W)), int(round(t * H)), int(round(r * W)), int(round(b * H)))
    if box[2] - box[0] < 8 or box[3] - box[1] < 8:
        raise TraceError("The region is too small: make it a box around the whole outline.")
    return Region(np.asarray(img.crop(box)), (float(box[0]), float(box[1])), (float(W), float(H)), None, 1, None, fr)


def load_view(source: str, page: int = 1, region: list[float] | None = None, long_side: int = 1600) -> Region:
    """For a preview: the page (region None) or a region, sized so its long side is about `long_side` px."""
    path = _source(source)
    fr = check_fracs(region)
    l, t, r, b = fr
    if path.suffix.lower() == ".pdf":
        with LOCK:
            doc, pg, _ = _pdf_page(path, page)
            try:
                w_pt, h_pt = pg.get_size()
            finally:
                doc.close()
        span_in = max((r - l) * w_pt, (b - t) * h_pt) / 72
        dpi = min(600.0, max(10.0, long_side / span_in))
        return load_region(source, page, region, dpi=dpi)
    reg = load_region(source, page, region)
    h, w = reg.rgb.shape[:2]
    f = long_side / max(w, h)
    if region is None:
        f = min(f, 1.0)
    if abs(f - 1) > 1e-3:
        img = Image.fromarray(reg.rgb).resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS)
        reg = Region(np.asarray(img), (reg.origin[0] * f, reg.origin[1] * f),
                     (reg.page_px[0] * f, reg.page_px[1] * f), None, 1, None, fr)
    return reg
