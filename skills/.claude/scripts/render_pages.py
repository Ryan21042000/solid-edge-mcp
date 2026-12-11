"""Render PDF pages to PNG so Claude can look at a shop drawing up close (read-only on the PDF).

Usage: py render_pages.py <pdf> <out_dir> [pages] [scale] [crop]
  pages  "all" (default), "2", "2-4" or "1,3"   (1-based)
  scale  2 = 144 dpi (default), 3 = 216 dpi, 4 = 288 dpi
  crop   optional fractions of the page "x0,y0,x1,y1", e.g. "0.5,0.5,1,1" = bottom-right quarter
Prints the PNG paths it wrote. Needs pypdfium2 (already used by KH DE Helper).
"""
import os
import sys

import pypdfium2 as pdfium


def page_list(spec, count):
    if spec in ("", "all"):
        return list(range(count))
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += range(int(a) - 1, int(b))
        else:
            out.append(int(part) - 1)
    return [p for p in out if 0 <= p < count]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    pdf_path, out_dir = sys.argv[1], sys.argv[2]
    spec = sys.argv[3] if len(sys.argv) > 3 else "all"
    scale = float(sys.argv[4]) if len(sys.argv) > 4 else 2
    crop = [float(v) for v in sys.argv[5].split(",")] if len(sys.argv) > 5 else None
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(pdf_path))[0]
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        for i in page_list(spec, len(pdf)):
            img = pdf[i].render(scale=scale).to_pil()
            tag = ""
            if crop:
                w, h = img.size
                img = img.crop((int(crop[0] * w), int(crop[1] * h), int(crop[2] * w), int(crop[3] * h)))
                tag = "_crop"
            path = os.path.join(out_dir, "%s_p%d%s.png" % (stem, i + 1, tag))
            img.save(path)
            print(path)
    finally:
        pdf.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
