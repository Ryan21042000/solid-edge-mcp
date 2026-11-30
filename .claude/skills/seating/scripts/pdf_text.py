"""Every text item of a drawing PDF in one go (dimensions, labels, notes) - the fastest first read of a drawing.
Usage (system Python, pypdfium2): python -I pdf_text.py <drawing.pdf> [--render out_dir]
--render also writes one PNG per page (200 dpi) to look at the views."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pypdfium2 as pdfium

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    doc = pdfium.PdfDocument(sys.argv[1])
    for i in range(len(doc)):
        page = doc[i]
        text = re.sub(r"\s+", " ", page.get_textpage().get_text_range()).replace("￾", "-")
        print(f"--- page {i + 1}/{len(doc)}\n{text}")
        if "--render" in sys.argv:
            out = Path(sys.argv[sys.argv.index("--render") + 1])
            out.mkdir(parents=True, exist_ok=True)
            page.render(scale=200 / 72).to_pil().save(out / f"page{i + 1}.png")
