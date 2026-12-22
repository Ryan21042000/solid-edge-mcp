"""Read a PDF: typed comments, text and page pictures (used by tools/pdf.py in a thread; no COM, no Solid Edge).

PDFium (pypdfium2) is NOT thread-safe and tool calls run in parallel threads: every use of it, here and in
solid_edge_mcp.trace, holds LOCK. Importing this package stays cheap (pypdfium2 is imported by read.py)."""
from __future__ import annotations

import threading

LOCK = threading.RLock()


class PdfError(ValueError):
    """A PDF that can't be read as asked; the message says why and what to change."""
