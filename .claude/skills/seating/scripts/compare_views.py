"""THREE-VIEW CHECK against the PDF drawing (user 2026-11-28: "compare with the 3 views in pdf file to see if it
matched"): the model's front / right / top captures (capture_view, fit=true, 2400 x 1500) are scaled onto the
drawing's views and their edges + silhouette painted RED over the drawing's black lines -> one PNG.
System Python (numpy, PIL):  python -I compare_views.py config.json out.png
config.json:
{"page": "<pdf_text.py --render page1.png (200 dpi)>",
 "views": {"front": {"capture": "...front.png", "h": [-13, 13], "v": [0, 28.01],
                     "origin_px": [753, 1535], "scale": [16.7, 16.7], "crop": [500, 1010, 1000, 1580]},
           "side":  {"capture": "...right.png", "h": [0, 31.76], "v": [0, 28.01],
                     "origin_px": [1903, 1534], "scale": [16.66, 16.64], "crop": [1860, 2470, 1010, 1580]},
           "top":   {"capture": "...top.png", "h": [-13, 13], "v": [0, 31.76],
                     "origin_px": [753, 874], "scale": [16.7, 16.6], "crop": [500, 1010, 300, 920]}}}
h / v = the model's envelope along the view's horizontal / vertical axis in inches (check_design: front x / z,
side y / z, top x / y); origin_px = the drawing pixel of h = 0, v = 0 (front: x 0 and the floor; side: the front of
the piece and the floor; top: x 0 and the front edge); scale = drawing px per inch (from two dimensions);
crop = [x0, x1, y0, y1] of the page to show. SE's right view = front on the left like a drawing side view; top
view = front at the bottom."""
from __future__ import annotations

import json
import sys

import numpy as np
from PIL import Image


def _main_run(counts: np.ndarray, gap: int = 25) -> tuple[int, int]:
    """[first, last] index of the heaviest run of non-zero counts (runs split by >= gap empty entries)."""
    idx = np.nonzero(counts)[0]
    runs, start = [], idx[0]
    for a, b in zip(idx, idx[1:]):
        if b - a >= gap:
            runs.append((start, a))
            start = b
    runs.append((start, idx[-1]))
    return max(runs, key=lambda r: counts[r[0]:r[1] + 1].sum())


def overlay(page: np.ndarray, v: dict) -> Image.Image:
    im = np.array(Image.open(v["capture"]).convert("RGB")).astype(np.int16)
    r, b = im[..., 0], im[..., 2]
    lum = im.mean(axis=2)
    mask = ((b - r) >= 5) | (lum < 120)           # model = bluish shading or dark edges; background/shadow = grey
    # the coordinate triad (dark lines below the model in front / side views) squashed the overlay (2026-11-28):
    # keep only the model = the heaviest block of rows, then of columns
    y0, y1 = _main_run(mask.sum(axis=1))
    mask[:y0], mask[y1 + 1:] = False, False
    x0, x1 = _main_run(mask.sum(axis=0))
    mask[:, :x0], mask[:, x1 + 1:] = False, False
    ys, xs = np.nonzero(mask)
    L, R, T, B = xs.min(), xs.max(), ys.min(), ys.max()
    inner = mask.copy()
    inner[1:-1, 1:-1] = mask[1:-1, 1:-1] & mask[:-2, 1:-1] & mask[2:, 1:-1] & mask[1:-1, :-2] & mask[1:-1, 2:]
    ry, rx = np.nonzero((mask & ~inner) | ((lum < 110) & mask))
    (h0, h1), (v0, v1) = v["h"], v["v"]
    hh = h0 + (rx - L) / (R - L) * (h1 - h0)
    vv = v1 - (ry - T) / (B - T) * (v1 - v0)
    px = np.round(v["origin_px"][0] + hh * v["scale"][0]).astype(int)
    py = np.round(v["origin_px"][1] - vv * v["scale"][1]).astype(int)
    out = page.copy()
    ok = (px >= 0) & (px < page.shape[1]) & (py >= 0) & (py < page.shape[0])
    out[py[ok], px[ok]] = (230, 20, 20)
    x0, x1, y0, y1 = v["crop"]
    return Image.fromarray(out[y0:y1, x0:x1].astype(np.uint8))


if __name__ == "__main__":
    cfg = json.load(open(sys.argv[1], encoding="utf-8-sig"))      # PowerShell writes a BOM
    page = np.array(Image.open(cfg["page"]).convert("RGB")).astype(np.int16)
    tiles = [overlay(page, v) for v in cfg["views"].values()]
    canvas = Image.new("RGB", (sum(t.width for t in tiles) + 10 * len(tiles), max(t.height for t in tiles)), "white")
    x = 0
    for t in tiles:
        canvas.paste(t, (x, 0))
        x += t.width + 10
    canvas.save(sys.argv[2])
    print(sys.argv[2])
