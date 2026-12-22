"""One call = what is on the pages of a PDF: comments word for word, the text layer, a picture per page.

Positions are FRACTIONS (0-1) of the page as displayed (rotation applied), top-left origin, as in trace_outline.
The PDF is only read."""
from __future__ import annotations

import ctypes
import io
import re
import time
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from . import LOCK, PdfError

PICTURE_PX = 2000        # long side of a page picture
MAX_DPI = 400.0          # a zoomed region is not blown up further than this
MAX_PICTURES = 6         # per call
AUTO_PAGES = 4           # without pages=: up to this many pages come complete, more = an overview first
PAGE_TEXT = 6000         # characters of page text, per page and per call
CALL_TEXT = 24000
OVERVIEW_TEXT = 200
CALL_COMMENTS = 24000    # characters of comments per call
PNG_MAX = 1_500_000      # a bigger PNG (photos) goes out as JPEG
_GRID = 100_000          # PageToDevice works in whole pixels: a fine virtual page

KINDS = {1: "note", 3: "text box", 4: "line / arrow", 5: "rectangle", 6: "ellipse", 7: "polygon / cloud", 8: "polyline",
         9: "highlight", 10: "underline", 11: "squiggly underline", 12: "strikeout", 13: "stamp", 14: "insert text",
         15: "freehand", 17: "file attachment", 28: "redaction"}      # links, popups and form fields are no comments
ON_TEXT = {9, 10, 11, 12}


def parse_pages(pages: str | int | None, count: int) -> list[int] | None:
    """"2", "1-3", "2,5" -> page numbers (1-based), in the order given; None = not given."""
    if pages is None or str(pages).strip() == "":
        return None
    out: list[int] = []
    for part in str(pages).split(","):
        m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", part)
        if not m:
            raise PdfError(f'pages {pages!r} is not understood: use "2", "1-3" or "2,5".')
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if not 1 <= a <= b <= count:
            raise PdfError(f"Page {part.strip()} does not exist: the PDF has {count} page(s).")
        out += [n for n in range(a, b + 1) if n not in out]
    return out


def check_region(region: list[float] | None) -> tuple[float, float, float, float] | None:
    if region is None:
        return None
    try:
        l, t, r, b = (float(v) for v in region)
    except (TypeError, ValueError):
        l = t = r = b = -1.0
    if not (0 <= l < r <= 1 and 0 <= t < b <= 1):
        raise PdfError("region must be [left, top, right, bottom] page fractions (0-1, top-left = 0, 0) with "
                       "left < right and top < bottom.")
    return l, t, r, b


# ---- positions ------------------------------------------------------------------------------------------------------
def _to_display(page: Any, x: float, y: float) -> tuple[float, float]:
    px, py = ctypes.c_int(), ctypes.c_int()
    raw.FPDF_PageToDevice(page, 0, 0, _GRID, _GRID, 0, x, y, px, py)
    return px.value / _GRID, py.value / _GRID


def _to_page(page: Any, fx: float, fy: float) -> tuple[float, float]:
    x, y = ctypes.c_double(), ctypes.c_double()
    raw.FPDF_DeviceToPage(page, 0, 0, _GRID, _GRID, 0, round(fx * _GRID), round(fy * _GRID), x, y)
    return x.value, y.value


def _box(page: Any, l: float, b: float, r: float, t: float) -> list[float]:
    (x1, y1), (x2, y2) = _to_display(page, l, b), _to_display(page, r, t)
    return [round(v, 3) for v in (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))]


def _overlap(a: Any, b: Any) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


# ---- comments -------------------------------------------------------------------------------------------------------
def _string(annot: Any, key: bytes) -> str:
    n = raw.FPDFAnnot_GetStringValue(annot, key, None, 0)
    if n <= 2:
        return ""
    buf = ctypes.create_string_buffer(n)
    raw.FPDFAnnot_GetStringValue(annot, key, ctypes.cast(buf, ctypes.POINTER(raw.FPDF_WCHAR)), n)
    return buf.raw[:n - 2].decode("utf-16-le", "replace").replace("\r\n", "\n").replace("\r", "\n").strip()


def _plain(rich: str) -> str:
    """Rich text (XHTML) of a comment -> its words."""
    import html
    s = re.sub(r"(?i)</p\s*>|<br\s*/?>", "\n", rich)
    return "\n".join(x for x in (ln.strip() for ln in html.unescape(re.sub(r"<[^>]+>", "", s)).split("\n")) if x)


def _marked_text(annot: Any, tp: Any) -> str:
    """The words under a highlight / strikeout / underline."""
    parts = []
    for i in range(raw.FPDFAnnot_CountAttachmentPoints(annot)):
        q = raw.FS_QUADPOINTSF()
        if raw.FPDFAnnot_GetAttachmentPoints(annot, i, q):
            xs, ys = (q.x1, q.x2, q.x3, q.x4), (q.y1, q.y2, q.y3, q.y4)
            parts.append(tp.get_text_bounded(min(xs), min(ys), max(xs), max(ys)).strip())
    return " ".join(p for p in parts if p)


def comments_of(page: Any, number: int, tp: Any) -> tuple[list[dict], list[dict]]:
    """(comments with words, marks without words) of one page."""
    said, marks = [], []
    for i in range(raw.FPDFPage_GetAnnotCount(page)):
        annot = raw.FPDFPage_GetAnnot(page, i)
        if not annot:
            continue
        try:
            sub = raw.FPDFAnnot_GetSubtype(annot)
            if sub not in KINDS:
                continue
            rc = raw.FS_RECTF()
            raw.FPDFAnnot_GetRect(annot, rc)
            item: dict[str, Any] = {"id": f"{number}.{i + 1}", "kind": KINDS[sub],
                                    "box": _box(page, rc.left, rc.bottom, rc.right, rc.top)}
            text = _string(annot, b"Contents") or _plain(_string(annot, b"RC"))
            on = _marked_text(annot, tp) if sub in ON_TEXT else ""
            if on:
                item["on_text"] = on
            if author := _string(annot, b"T"):
                item["author"] = author
            if m := re.match(r"D:(\d{4})(\d\d)(\d\d)", _string(annot, b"M")):
                item["date"] = "-".join(m.groups())
            if state := _string(annot, b"State"):
                item["state"] = state
            if parent := raw.FPDFAnnot_GetLinkedAnnot(annot, b"IRT"):
                k = raw.FPDFPage_GetAnnotIndex(page, parent)
                raw.FPDFPage_CloseAnnot(parent)
                if k >= 0:
                    item["reply_to"] = f"{number}.{k + 1}"
            if raw.FPDFAnnot_GetFlags(annot) & (raw.FPDF_ANNOT_FLAG_HIDDEN | raw.FPDF_ANNOT_FLAG_NOVIEW):
                item["hidden"] = True
            if text or on:
                said.append({"id": item.pop("id"), "text": text, **item})
            else:
                marks.append(item)
        finally:
            raw.FPDFPage_CloseAnnot(annot)
    return said, marks


def group_marks(marks: list[dict]) -> list[dict]:
    """Marks without words, by kind: [{"kind", "count", "boxes"}] (a freehand note can be dozens of strokes)."""
    out: dict[str, dict] = {}
    for m in marks:
        g = out.setdefault(m["kind"], {"kind": m["kind"], "count": 0, "boxes": []})
        g["count"] += 1
        if len(g["boxes"]) < 10:
            g["boxes"].append(m["box"])
    return list(out.values())


# ---- text and page kind ---------------------------------------------------------------------------------------------
def clean_text(text: str) -> str:
    lines = (re.sub(r"[ \t\u00a0]+", " ", ln).strip() for ln in text.replace("\r", "\n").split("\n"))
    return "\n".join(ln for ln in lines if ln)


def page_kind(page: Any, text: str) -> str:
    """"text" | "scan" (a picture without text) | "scan with text" | "lines only" (text drawn as lines) | "blank"."""
    w, h = page.get_size()
    big, drawn = 0.0, False
    for o in page.get_objects(max_depth=3):
        if o.type == raw.FPDF_PAGEOBJ_IMAGE:
            l, b, r, t = o.get_bounds()
            big = max(big, abs((r - l) * (t - b)) / (w * h))
        elif o.type in (raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_SHADING):
            drawn = True
    words = len(re.findall(r"\w", text)) >= 40
    if big > 0.5:
        return "scan with text" if words else "scan"
    if text:
        return "text"
    return "lines only" if drawn or big else "blank"


NOTES = {"scan": "No text in this page, it is a picture: read dimensions and notes from the page picture.",
         "scan with text": "The page is a picture with some text on top: the text can be incomplete, compare it with the "
                           "page picture.",
         "lines only": "The writing on this page is drawn as lines, not text: read it from the page picture."}


# ---- picture --------------------------------------------------------------------------------------------------------
def picture(page: Any, region: tuple[float, float, float, float] | None) -> tuple[bytes, str]:
    """(bytes, "png" | "jpeg") of the page or the region, long side PICTURE_PX."""
    w, h = page.get_size()
    l, t, r, b = region or (0.0, 0.0, 1.0, 1.0)
    scale = min(PICTURE_PX / max((r - l) * w, (b - t) * h), MAX_DPI / 72)
    img = page.render(scale=scale, crop=(l * w, (1 - b) * h, (1 - r) * w, t * h)).to_pil().convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    if buf.tell() <= PNG_MAX:
        return buf.getvalue(), "png"
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue(), "jpeg"


# ---- the call -------------------------------------------------------------------------------------------------------
def _open(source: str) -> tuple[Path, Any]:
    path = Path(source)
    if not path.is_file():
        raise PdfError(f"File not found: {source} (give the full path).")
    if path.suffix.lower() != ".pdf":
        raise PdfError(f"{path.name} is not a PDF.")
    try:
        doc = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as e:
        why = "it needs a password" if "password" in str(e).lower() else str(e)
        raise PdfError(f"Can't open {path.name}: {why}.") from None
    try:
        if doc.get_formtype() != raw.FORMTYPE_NONE:
            doc.init_forms()         # filled-in form fields show in the pictures
    except Exception:   # noqa: BLE001 - pictures without the form fields are still useful
        pass
    return path, doc


def read_pdf(source: str, pages: str | int | None = None, region: list[float] | None = None,
             pictures: bool = True) -> tuple[dict, list[tuple[int, bytes, str]]]:
    """-> (result, [(page number, picture bytes, format), ...]). See the tool's description."""
    t0 = time.perf_counter()
    reg = check_region(region)
    with LOCK:
        path, doc = _open(source)
        try:
            info, shots = _read(path, doc, pages, reg, pictures)
        finally:
            doc.close()
    info["elapsed_s"] = round(time.perf_counter() - t0, 2)
    return info, shots


def _read(path: Path, doc: Any, pages: str | int | None, reg: tuple | None,
          pictures: bool) -> tuple[dict, list[tuple[int, bytes, str]]]:
    count = len(doc)
    wanted = parse_pages(pages, count)
    if reg and len(wanted or range(count)) != 1:
        raise PdfError("region needs ONE page: give pages as well.")
    overview = wanted is None and count > AUTO_PAGES
    wanted = wanted or list(range(1, count + 1))
    info: dict[str, Any] = {"file": path.name, "page_count": count, "comment_count": 0, "pages": []}
    shots: list[tuple[int, bytes, str]] = []
    no_picture, cut_text, cut_comments, elsewhere = [], [], {}, {}
    text_left, comments_left = CALL_TEXT, CALL_COMMENTS
    for n in range(1, count + 1):
        page = doc[n - 1]
        tp = page.get_textpage()
        try:
            said, marks = comments_of(page, n, tp)
            info["comment_count"] += len(said)
            if n not in wanted:
                if said or marks:
                    elsewhere[str(n)] = len(said) + len(marks)
                continue
            out: dict[str, Any] = {"page": n, "size_in": [round(v / 72, 2) for v in page.get_size()]}
            text = clean_text(tp.get_text_bounded())
            out["kind"] = page_kind(page, text)
            if reg:
                out["region"] = list(reg)
                (x1, y1), (x2, y2) = _to_page(page, reg[0], reg[1]), _to_page(page, reg[2], reg[3])
                text = clean_text(tp.get_text_bounded(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
                said = [c for c in said if _overlap(c["box"], reg)]
                marks = [m for m in marks if _overlap(m["box"], reg)]
            if out["kind"] in NOTES:
                out["note"] = NOTES[out["kind"]]
            out["comments"] = []
            for c in said:
                size = len(c["text"]) + len(c.get("on_text", "")) + 60
                if size > comments_left and out["comments"] + info["pages"]:
                    cut_comments[str(n)] = cut_comments.get(str(n), 0) + 1
                    continue
                comments_left -= size
                out["comments"].append(c)
            if marks:
                out["marks_without_text"] = group_marks(marks)
            room = min(OVERVIEW_TEXT if overview else PAGE_TEXT, max(text_left, 0))
            if len(text) > room:
                cut_text.append(n)
                text = text[:room]
            text_left -= len(text)
            out["text"] = text
            if pictures and not overview:
                if len(shots) < MAX_PICTURES:
                    shots.append((n, *picture(page, reg)))
                else:
                    no_picture.append(n)
            info["pages"].append(out)
        finally:
            tp.close()
            page.close()
    if elsewhere:
        info["comments_on_other_pages"] = elsewhere
    if cut_comments:
        info["comments_left_out"] = {"by_page": cut_comments, "note": "Too many for one call: call these pages again, "
                                                                       "fewer at a time."}
    if overview:
        info["next"] = (f"OVERVIEW of a {count}-page PDF: all comments, the first words of each page, no pictures. Call "
                        f'again with pages="..." (up to {MAX_PICTURES} pictures per call) for the pages the job needs.')
    elif cut_text:
        info["text_cut_on_pages"] = {"pages": cut_text, "note": "Only the first part of the text is here: call the page "
                                                                  "alone, or with region=, for the rest."}
    if no_picture:
        info["no_picture_for_pages"] = no_picture
    return info, shots
