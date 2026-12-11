"""Fast first read of a shop drawing PDF: every dimension placed in its VIEW, with its direction, plus the
components table, materials and notes - so the drawing is read from a table, and the page images are only glanced
at (the marked-up PNG shows which view is which).

Usage (system Python: numpy, PIL, pypdfium2):
    python -I drawing_read.py <drawing.pdf> <out_dir>
Prints the summary; writes <out_dir>/page<N>.png (marked up: view boxes V1, V2 ... with their labels) and
<out_dir>/read.json (everything, machine-readable).

How: text objects with their position + angle (pypdfium2), mapped to the page as displayed (rotation handled);
views = connected regions of ink on a low-res render; each dimension goes to the view whose region holds it
(or the nearest). A dimension READ left-to-right measures across (horizontal); read bottom-to-top it measures
up/down (vertical). Chains = dimensions on one line of a view that add up to another dimension of that view.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image, ImageDraw

NUM = re.compile(r"^(R|DIA\.?\s*|Ã˜)?\s*(\d+(?:\.\d+)?)?(?:[ -]?(\d+)/(\d+))?\s*(\"|Â°|DEG)?$")
LABEL = re.compile(r"^(SECTION\b.*|DETAIL\b.*|.*\bVIEW\b.*|.*\bELEVATION\b.*|PLAN|ISOMETRIC)$", re.I)
RENDER_DPI = 100


# ---------- text objects ----------
def runs(page) -> list[dict]:
    """Text objects (split at line breaks) with page-space boxes and the dominant char angle."""
    tp = page.get_textpage()
    out, cur = [], []

    def flush():
        chars = [c for c in cur if not c[0].isspace()]
        if chars:
            text = "".join(c[0] for c in cur).strip()
            l = min(c[1] for c in chars); b = min(c[2] for c in chars)
            r = max(c[3] for c in chars); t = max(c[4] for c in chars)
            ang = Counter(round(c[5], 1) for c in chars).most_common(1)[0][0]
            # text HEIGHT = size across the line of text (min(w, h) would take a narrow '1''s width)
            across_x = abs(math.sin(ang)) > 0.7          # text runs along page y -> height is the x size
            h = sorted((c[3] - c[1]) if across_x else (c[4] - c[2]) for c in chars)[len(chars) // 2]
            out.append({"text": re.sub(r"\s+", " ", text), "box": [l, b, r, t], "angle": ang, "char_h": h})
        cur.clear()
    for i in range(tp.count_chars()):
        ch = chr(raw.FPDFText_GetUnicode(tp, i))
        if ch in "\r\n":
            flush()
            continue
        l, b, r, t = tp.get_charbox(i)
        if not ch.isspace():
            prev = next((c for c in reversed(cur) if not c[0].isspace()), None)
            if prev is not None:
                size = max(prev[3] - prev[1], prev[4] - prev[2], r - l, t - b, 1.0)
                gap = max(l - prev[3], prev[1] - r, b - prev[4], prev[2] - t, 0.0)
                # a separate text object without a line break: two NUMBERS split at 0.6 (30 / 32 sat 0.8 apart,
                # a space ~0.3); words only at 1.2 (label spaces reach ~0.6: "SECTION  B-B")
                numeric = prev[0] in "0123456789/" and ch in "0123456789"
                if gap > (0.6 if numeric else 1.2) * size:
                    flush()
        cur.append((ch, l, b, r, t, raw.FPDFText_GetCharAngle(tp, i)))
    flush()
    return out


def to_display(page, img_w: int, img_h: int):
    """page-space (x, y) -> pixel (px, py) of the rendered (rotated) image."""
    def f(x, y):
        px, py = ctypes_int(), ctypes_int()
        raw.FPDF_PageToDevice(page, 0, 0, img_w, img_h, 0, x, y, px, py)
        return px.value, py.value
    return f


def ctypes_int():
    import ctypes
    return ctypes.c_int()


def display_angle(page_angle: float, rotation: int) -> float:
    """Text direction on the displayed page, degrees: 0 = reads left-to-right, 90 = reads bottom-to-top."""
    deg = (math.degrees(page_angle) + rotation) % 360
    # pdfium char angle is clockwise from the page x axis
    return (-deg) % 360


# ---------- values ----------
def value(text: str) -> tuple[float, str] | None:
    t = text.replace("Ã˜", "DIA ").strip()
    m = NUM.match(t)
    if not m or not (m.group(2) or m.group(3)):
        return None
    whole = float(m.group(2)) if m.group(2) else 0.0
    frac = Fraction(int(m.group(3)), int(m.group(4))) if m.group(3) else Fraction(0)
    if m.group(3) and int(m.group(4)) == 0:
        return None
    v = whole + float(frac)
    kind = "angle" if m.group(5) in ("Â°", "DEG") else ("radius" if m.group(1) == "R" else
                                                         ("diameter" if m.group(1) else "length"))
    return v, kind


def fmt(v: float) -> str:
    w = int(v)
    fr = Fraction(v - w).limit_denominator(64)
    if fr == 0:
        return f'{w}"'
    return f'{w}-{fr}"' if w else f'{fr}"'


def merge_fractions(items: list[dict]) -> list[dict]:
    """'12' + '1/4' written as two objects on one line, side by side -> '12 1/4'."""
    used = set()
    wholes = [i for i in items if re.fullmatch(r"\d+", i["text"])]
    fracs = [i for i in items if re.fullmatch(r"\d+/\d+", i["text"])]
    for a in wholes:
        best = None
        for f in fracs:
            if id(f) in used:
                continue
            ch = max(a["char_h"], f["char_h"])
            if abs(f["cy"] - a["cy"]) < 0.6 * ch and 0 <= f["x1"] - a["x2"] < 1.5 * ch:
                if best is None or f["x1"] < best["x1"]:
                    best = f
        if best is not None:
            a["text"] = f"{a['text']} {best['text']}"
            a["x2"], a["cx"] = best["x2"], (a["x1"] + best["x2"]) / 2
            used.add(id(best))
    return [i for i in items if id(i) not in used]


def merge_stacked(items: list[dict]) -> list[dict]:
    """Stacked fractions drawn as separate objects: whole number + small numerator above small denominator."""
    nums = [i for i in items if re.fullmatch(r"\d+", i["text"])]
    used = set()
    for a in nums:
        if id(a) in used:
            continue
        small = [s for s in nums if s is not a and id(s) not in used and s["char_h"] < 0.8 * a["char_h"]
                 and abs(s["cx"] - (a["right"] + 0.6 * a["char_h"])) < 1.2 * a["char_h"]
                 and abs(s["cy"] - a["cy"]) < 1.2 * a["char_h"]]
        if len(small) >= 2:
            small.sort(key=lambda s: s["cy"])
            n, d = small[0], small[-1]
            if int(d["text"]) in (2, 4, 8, 16, 32, 64) and int(n["text"]) < int(d["text"]):
                a["text"] = f"{a['text']} {n['text']}/{d['text']}"
                used.update({id(n), id(d)})
    return [i for i in items if id(i) not in used]


def direction(dark: np.ndarray, it: dict) -> str:
    """Which way the dimension measures, from its DIMENSION LINE (the text itself always reads left-to-right on
    unidirectional drawings): a line continuing left/right of the number = horizontal, above/below = vertical.
    Score = share of columns (rows) in a short strip beside the text that hold ink, best side per axis."""
    h, w = dark.shape
    ch = max(it["char_h"], 4.0)
    gap, band = int(0.3 * ch) + 1, max(1, int(0.3 * ch))
    cx, cy = int(it["cx"]), int(it["cy"])

    def frac(sl):
        return float(sl.any(axis=0).mean()) if sl.size else 0.0

    def fracv(sl):
        return float(sl.any(axis=1).mean()) if sl.size else 0.0
    x1, x2, y1, y2 = int(it["x1"]), int(it["x2"]), int(it["y1"]), int(it["y2"])
    rows = slice(max(cy - band, 0), min(cy + band + 1, h))
    cols = slice(max(cx - band, 0), min(cx + band + 1, w))
    hs = vs = 0.0
    for ln in (int(1.0 * ch) + 2, int(2.5 * ch) + 2):   # short strip: small dims have short line pieces
        left = frac(dark[rows, max(x1 - gap - ln, 0):max(x1 - gap, 0)])
        right = frac(dark[rows, min(x2 + gap, w):min(x2 + gap + ln, w)])
        up = fracv(dark[max(y1 - gap - ln, 0):max(y1 - gap, 0), cols])
        down = fracv(dark[min(y2 + gap, h):min(y2 + gap + ln, h), cols])
        hs, vs = max(hs, left, right), max(vs, up, down)
    if max(hs, vs) < 0.5:
        return "?"
    return "horizontal" if hs >= vs else "vertical"


def strip_long_lines(a: np.ndarray, share: float = 0.5) -> np.ndarray:
    """Remove sheet borders / frame lines: rows or columns with an ink run longer than `share` of the page."""
    a = a.copy()
    h, w = a.shape
    for axis, n, lim in ((0, w, h), (1, h, w)):
        for k in range(n):
            line = a[:, k] if axis == 0 else a[k, :]
            if line.sum() > share * lim:
                # longest run
                runs_ = np.diff(np.concatenate(([0], line.view(np.int8), [0])))
                starts, ends = np.nonzero(runs_ == 1)[0], np.nonzero(runs_ == -1)[0]
                if len(starts) and (ends - starts).max() > share * lim:
                    if axis == 0:
                        a[:, k] = False
                    else:
                        a[k, :] = False
    return a


# ---------- views ----------
def regions(img: Image.Image, grow: int = 5) -> list[list[int]]:
    """Boxes of connected ink regions (dilated by `grow` px) on the low-res render, sheet borders removed."""
    a = strip_long_lines(np.asarray(img.convert("L")) < 200)
    h, w = a.shape
    k = grow
    d = np.zeros_like(a)
    ys, xs = np.nonzero(a)
    for dy in range(-k, k + 1, 2):
        for dx in range(-k, k + 1, 2):
            yy, xx = np.clip(ys + dy, 0, h - 1), np.clip(xs + dx, 0, w - 1)
            d[yy, xx] = True
    seen = np.zeros_like(d)
    boxes = []
    for y0, x0 in zip(*np.nonzero(d)):
        if seen[y0, x0]:
            continue
        stack = [(y0, x0)]
        seen[y0, x0] = True
        x1 = x2 = x0
        y1 = y2 = y0
        n = 0
        while stack:
            y, x = stack.pop()
            n += 1
            x1, x2, y1, y2 = min(x1, x), max(x2, x), min(y1, y), max(y2, y)
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and d[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        if n > 400:
            boxes.append([x1, y1, x2, y2])
    return boxes


def geometry_mask(img: Image.Image) -> np.ndarray:
    """Dark, grey-ish pixels = part geometry. Coloured ink (teal / blue / red dimensions, notes) is left out."""
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    spread = np.max(a, axis=2) - np.min(a, axis=2)
    return (np.mean(a, axis=2) < 170) & (spread < 40)


def inside(b, x, y, pad=0):
    return b[0] - pad <= x <= b[2] + pad and b[1] - pad <= y <= b[3] + pad


# ---------- title block / tables (their numbers are not dimensions) ----------
TITLE_KEYS = ("OVERALL DIMENSIONS", "DESCRIPTION", "KH MODEL NUMBER", "PROJECT", "REG ID", "CUSTOMER NUMBER",
              "SHEET", "REVISION", "REVISIONS", "DRAWN BY", "SCALE", "DATE")
MODEL_RE = re.compile(r"^\w{6,}-[A-Z]\d?$")


def title_fields(items: list[dict], H: int) -> dict:
    """Title-block value = the nearest text to the right of (or just below) its label."""
    out = {}
    for key in ("OVERALL DIMENSIONS", "DESCRIPTION", "KH MODEL NUMBER", "PROJECT"):
        lab = next((i for i in items if i["text"].upper() == key), None)
        if lab is None:
            continue
        cand = [i for i in items if i is not lab and i["cx"] > lab["x2"] and abs(i["cy"] - lab["cy"]) < 0.02 * H
                and i["text"].upper() not in TITLE_KEYS]
        if cand:
            out[key.lower().replace(" ", "_")] = min(cand, key=lambda i: max(i["x1"] - lab["x2"], 0) +
                                                       3 * abs(i["cy"] - lab["cy"]))["text"]
    return out


def no_dim_zones(items: list[dict], W: int, H: int) -> list[list[float]]:
    """Title block, revision list and components table: rectangles whose numbers are not dimensions."""
    zones = []
    for i in items:
        if i["text"].upper() in TITLE_KEYS:
            zones.append([i["x1"] - 0.1 * W, i["y1"] - 0.01 * H, W, i["y2"] + 0.05 * H])
        elif MODEL_RE.match(i["text"]):
            ch = i["char_h"]
            zones.append([i["x1"], i["y1"] - 0.4 * ch, W, i["y2"] + 0.4 * ch])   # the whole table row
    return zones


# ---------- tables ----------
def components(text: str) -> list[dict]:
    rows = []
    n = r"(\d+/\d+|\d+(?:\.\d+)?(?:\s+\d+/\d+)?)"
    for m in re.finditer(rf"(\w{{6,}}-[A-Z]\d?)\s+([A-Z][A-Z /&,'-]*?)\s+{n}\s*X\s*{n}\s*X\s*{n}", text):
        rows.append({"model": m.group(1), "description": m.group(2).strip(),
                     "size_W_D_H": [s.strip() for s in m.group(3, 4, 5)]})
    return rows


def materials(text: str) -> str | None:
    m = re.search(r"MATERIAL SPECIFICATIONS\s+MATERIAL\s+KH DESCRIPTION\s+(.*?)\s+(The colors|COMPONENTS)", text)
    return m.group(1) if m else None


# ---------- main ----------
def read(pdf: str, out_dir: str) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(pdf)
    result = {"file": Path(pdf).name, "title": {}, "pages": []}
    all_text = []
    for pno in range(len(doc)):
        page = doc[pno]
        rot = page.get_rotation()
        img = page.render(scale=RENDER_DPI / 72).to_pil()
        W, H = img.size
        mp = to_display(page, W, H)
        items = []
        for r in runs(page):
            l, b, rr, t = r["box"]
            pts = [mp(l, b), mp(rr, t), mp(l, t), mp(rr, b)]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            ang = display_angle(r["angle"], rot)
            horiz_text = min(abs(ang - 0), abs(ang - 360), abs(ang - 180)) < 20
            ch = r["char_h"] * RENDER_DPI / 72
            items.append({"text": r["text"], "x1": min(xs), "y1": min(ys), "x2": max(xs), "y2": max(ys),
                          "cx": (min(xs) + max(xs)) / 2, "cy": (min(ys) + max(ys)) / 2,
                          "right": max(xs) if horiz_text else (min(xs) + max(xs)) / 2,
                          "reads": "across" if horiz_text else "up", "char_h": ch})
        all_text.append(" ".join(i["text"] for i in items))
        items = merge_fractions(merge_stacked(items))
        # views = the GEOMETRY only: dark, uncoloured ink (dimensions / notes are drawn in colour on these
        # sheets) with all text masked, so labels / notes / dimension lines don't glue views together
        geo = geometry_mask(img)
        for i in items:
            geo[max(int(i["y1"]) - 2, 0):int(i["y2"]) + 3, max(int(i["x1"]) - 2, 0):int(i["x2"]) + 3] = False
        small = Image.fromarray(np.where(geo, 0, 255).astype(np.uint8)).resize((W // 4, H // 4))
        boxes = [[v * 4 for v in b] for b in regions(small, grow=7)]
        boxes = [b for b in boxes if (b[2] - b[0]) * (b[3] - b[1]) > 0.003 * W * H]
        boxes.sort(key=lambda b: (b[1] // (H / 6), b[0]))
        views = [{"id": f"V{k + 1}", "box_pct": [round(b[0] / W * 100), round(b[1] / H * 100),
                                                 round(b[2] / W * 100), round(b[3] / H * 100)],
                  "label": None, "dims": [], "_b": b} for k, b in enumerate(boxes)]

        def view_of(x, y, meas="?"):
            """A horizontal dimension belongs to the view it spans above / below it; a vertical one to the view
            beside it; else the view holding the point; else the nearest."""
            if not views:
                return None
            pad = 0.01 * W
            if meas == "horizontal":   # dimensions usually sit ABOVE the view they measure: favour that view
                cand = [v for v in views if v["_b"][0] - pad <= x <= v["_b"][2] + pad]
                if cand:
                    return min(cand, key=lambda v: 0 if v["_b"][1] <= y <= v["_b"][3]
                               else (0.7 * (v["_b"][1] - y) if y < v["_b"][1] else y - v["_b"][3]))
            if meas == "vertical":
                cand = [v for v in views if v["_b"][1] - pad <= y <= v["_b"][3] + pad]
                if cand:
                    return min(cand, key=lambda v: 0 if v["_b"][0] <= x <= v["_b"][2]
                               else min(abs(x - v["_b"][0]), abs(x - v["_b"][2])))
            hit = [v for v in views if inside(v["_b"], x, y)]
            if hit:
                return min(hit, key=lambda v: (v["_b"][2] - v["_b"][0]) * (v["_b"][3] - v["_b"][1]))
            return min(views, key=lambda v: math.dist((x, y), ((v["_b"][0] + v["_b"][2]) / 2,
                                                              (v["_b"][1] + v["_b"][3]) / 2)))
        loose = []
        dark = np.asarray(img.convert("L")) < 200
        # text pixels must not count as dimension lines
        for i in items:
            dark[int(i["y1"]):int(i["y2"]) + 1, int(i["x1"]):int(i["x2"]) + 1] = False
        zones = no_dim_zones(items, W, H)
        for k, v in title_fields(items, H).items():
            result["title"].setdefault(k, v)
        for i in items:
            val = value(i["text"])
            if val is not None and (val[0] > 400 or any(inside(z, i["cx"], i["cy"]) for z in zones)):
                continue
            if val is not None:
                meas = direction(dark, i)
                if meas == "?" and i["reads"] == "up":
                    meas = "vertical"
                v = view_of(i["cx"], i["cy"], meas)
                d = {"value": round(val[0], 5), "text": fmt(val[0]) if val[1] == "length" else i["text"],
                     "kind": val[1], "measures": meas,
                     "at_pct": [round(i["cx"] / W * 100, 1), round(i["cy"] / H * 100, 1)]}
                (v["dims"] if v else loose).append(d)
            elif LABEL.match(i["text"]) and len(i["text"]) < 40:
                # a view label sits under (or next to) its view: nearest view below-or-overlapping
                cand = [v for v in views if v["_b"][1] - 20 < i["cy"]]
                if cand:
                    v = min(cand, key=lambda v: math.dist((i["cx"], i["cy"]), ((v["_b"][0] + v["_b"][2]) / 2,
                                                                                v["_b"][3])))
                    v["label"] = (v["label"] + " / " if v["label"] else "") + i["text"]
        for v in views:
            v["dims"].sort(key=lambda d: (d["measures"], d["at_pct"][1] if d["measures"] == "horizontal"
                                          else d["at_pct"][0], d["at_pct"][0]))
            v["chains"] = chains(v["dims"])
        page_out = {"page": pno + 1, "views": [{k: v[k] for k in ("id", "label", "box_pct", "dims", "chains")}
                                               for v in views if v["dims"] or v["label"]],
                    "dims_outside_views": loose}
        result["pages"].append(page_out)
        # marked-up image
        mark = img.copy()
        dr = ImageDraw.Draw(mark)
        for v in views:
            if v["dims"] or v["label"]:
                b = v["_b"]
                dr.rectangle(b, outline=(220, 0, 0), width=3)
                dr.text((b[0] + 4, b[1] + 4), v["id"], fill=(220, 0, 0))
        mark.save(out / f"page{pno + 1}.png")
    text = " ".join(all_text)
    result["components"] = components(text)
    result["materials"] = materials(text)
    result["notes"] = [n.strip() for n in re.findall(r"((?:[A-Z][A-Z0-9/'\-.,()]+ ){4,}[A-Z0-9/'\-.,()]+\.?)", text)
                       if len(n) > 30 and not n.startswith(("PAINT GRAIN", "MATERIAL SPEC"))][:20]
    (out / "read.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def chains(dims: list[dict]) -> list[str]:
    """Runs of same-direction lengths on one line (same y for horizontal, same x for vertical) that add up to
    another length of the view."""
    out = []
    lengths = [d for d in dims if d["kind"] == "length"]
    for meas, axis in (("horizontal", 1), ("vertical", 0)):
        ds = [d for d in lengths if d["measures"] == meas]
        lines: dict[float, list] = {}
        for d in ds:
            key = next((k for k in lines if abs(k - d["at_pct"][axis]) < 0.8), d["at_pct"][axis])
            lines.setdefault(key, []).append(d)
        totals = {round(d["value"], 4) for d in ds}
        for key, row in lines.items():
            if len(row) < 2:
                continue
            row.sort(key=lambda d: d["at_pct"][1 - axis])
            s = round(sum(d["value"] for d in row), 4)
            tag = " = " + fmt(s) + (" (matches an overall dim)" if s in totals else "")
            out.append(f"{meas}: " + " + ".join(d["text"] for d in row) + tag)
    return out


def summary(r: dict) -> str:
    lines = [f"DRAWING {r['file']}"]
    if r["title"]:
        lines.append("  TITLE " + "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in r["title"].items()))
        size = [value(s.strip()) for s in re.split(r"\s*X\s*", r["title"].get("overall_dimensions", ""))]
        if len(size) == 3 and all(size):
            r["expected_size"] = [round(s[0], 4) for s in size]
            lines.append(f"  EXPECTED SIZE W x D x H (title block) = {r['expected_size']}  -> check_design expected_size")
    for c in r["components"]:
        lines.append(f"  COMPONENT {c['model']}  {c['description']}  W x D x H = {' x '.join(c['size_W_D_H'])}")
    if r["materials"]:
        lines.append(f"  MATERIALS {r['materials']}")
    for p in r["pages"]:
        lines.append(f"PAGE {p['page']}")
        for v in p["views"]:
            lines.append(f"  {v['id']} {v['label'] or '(no label)'}  at {v['box_pct']}%")
            h = [d["text"] for d in v["dims"] if d["measures"] == "horizontal"]
            vv = [d["text"] for d in v["dims"] if d["measures"] == "vertical"]
            un = [d["text"] for d in v["dims"] if d["measures"] == "?"]
            if h:
                lines.append("    across: " + ", ".join(h))
            if vv:
                lines.append("    up/down: " + ", ".join(vv))
            if un:
                lines.append("    direction unclear (look at the image): " + ", ".join(un))
            for c in v["chains"]:
                lines.append("    chain " + c)
        if p["dims_outside_views"]:
            lines.append("  other dims: " + ", ".join(d["text"] for d in p["dims_outside_views"]))
    for n in r["notes"]:
        lines.append(f"  NOTE {n}")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(summary(read(sys.argv[1], sys.argv[2])))
