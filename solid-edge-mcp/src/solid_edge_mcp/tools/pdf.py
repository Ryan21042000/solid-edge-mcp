"""read_pdf: comments, text and page pictures of a PDF in one call.

Read-only and COM-free: runs in a worker thread, never on the Solid Edge COM thread (works without Solid Edge).
pypdfium2 / pillow are imported on the first call only."""
from __future__ import annotations

import asyncio
import json
import time

from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ToolError

from ..app import READ_ONLY, _elapsed, _log_call, _log_problem, _tool_error, mcp


@mcp.tool(annotations=READ_ONLY, structured_output=False)
async def read_pdf(source: str, pages: str | int | None = None, region: list[float] | None = None,
                   pictures: bool = True) -> list:
    """Read a PDF (drawing, spec, marked-up review copy) in ONE call: per page the typed COMMENTS word for word, the
    text, and a sharp picture. The PDF is only read; Solid Edge is not needed. source = full path.
    pages "2", "1-3" or "2,5"; without it a PDF of up to 4 pages comes complete, a longer one as an overview (all
    comments, first words of each page, no pictures) to pick pages from. Up to 6 pictures per call.
    region [left, top, right, bottom] (page fractions 0-1, top-left = 0, 0) with one page = zoom: that area's
    picture, text and comments. pictures=false = comments and text only (the pages are already in the chat).
    Per page: kind ("text"; "scan" = a picture without text: read its dimensions off the page picture; "scan with
    text"; "lines only"; "blank"), text, comments [{id, text, kind, box, on_text = the words a highlight / strikeout
    sits on, author, date, reply_to, state}], marks_without_text (arrows, clouds, freehand: LOOK at them in the
    picture). comments_on_other_pages = comments on pages you did not ask for. A comment overrides the print under
    it; go through ALL comments by id."""
    args = {"source": source, "pages": pages, "region": region, "pictures": pictures}
    t0 = time.perf_counter()
    try:
        try:
            from ..pdf.read import read_pdf as run
        except ImportError as e:
            raise RuntimeError(f"read_pdf needs pillow and pypdfium2 ({e.name} is missing): reinstall the "
                               "server.") from None
        info, shots = await asyncio.to_thread(run, **args)
    except ToolError:
        raise
    except Exception as e:  # noqa: BLE001
        _log_call("read_pdf", "read", _elapsed(t0)[0], False)
        _log_problem(e, "read_pdf", args)
        raise _tool_error(e, "read_pdf") from None
    _log_call("read_pdf", "read", _elapsed(t0)[0], True)
    out: list = [json.dumps(info, ensure_ascii=False)]
    for n, data, fmt in shots:
        out += [f"Picture of page {n}:", Image(data=data, format=fmt)]
    return out
