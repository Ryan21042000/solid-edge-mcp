"""place_block 1.0.4 on an open, never-saved draft: list a library, centre blocks on bodies, several in one call,
only the used blocks stay. The placed blocks are LEFT in the draft.

Usage: .venv\\Scripts\\python.exe tests\\live\\live_block_notes.py <draft name> <library .dft> <placements .json>
placements = the `blocks` list of place_block (inches). Env LIVE_PICTURE=<png> saves a picture of the sheet."""
from __future__ import annotations

import asyncio
import base64
import json
import os
import sys
import time
from pathlib import Path

from solid_edge_mcp.app import mcp, worker
import solid_edge_mcp.server  # noqa: F401 - registers the tools

FAILS: list[str] = []


def check(what: str, ok: bool, info: object = "") -> None:
    print(("PASS" if ok else "FAIL"), what, info, flush=True)
    if not ok:
        FAILS.append(what)


async def call(tool: str, **args):
    t = time.time()
    try:
        r = await mcp.call_tool(tool, args)
    except Exception as e:  # noqa: BLE001 - the refusal text is what we check
        return None, str(e), time.time() - t
    content = getattr(r, "content", None) or (r[0] if isinstance(r, tuple) else r)
    return content, None, time.time() - t


def data(content) -> dict:
    return json.loads(content[0].text)


async def main() -> int:
    draft, lib, todo = sys.argv[1], str(Path(sys.argv[2]).resolve()), json.loads(Path(sys.argv[3]).read_text("utf-8"))
    mt, beside = os.path.getmtime(lib), sorted(os.listdir(Path(lib).parent))
    before = data((await call("place_block", draft=draft))[0])["blocks"]
    c, err, t = await call("place_block", draft=draft, library=lib)
    names = data(c)["blocks"] if c else []
    check("library listed", bool(names), err or f"{len(names)} blocks, {t:.1f}s")
    c, err, t = await call("place_block", draft=draft, library=lib)
    check("second listing from the cache", bool(c) and data(c)["blocks"] == names and t < 2, err or f"{t:.2f}s")
    check("listing leaves the draft's blocks alone", data((await call("place_block", draft=draft))[0])["blocks"] == before)
    first = next(b for b in todo if b.get("view") and b.get("body"))
    c, err, t = await call("place_block", draft=draft, library=lib, block="NO SUCH BLOCK", view=first["view"],
                           body=first["body"])
    check("unknown block refused", c is None and "no block" in (err or ""), f"{t:.2f}s")
    c, err, _ = await call("place_block", draft=draft, block=before[0], view=first["view"], body="NO SUCH BODY")
    check("unknown body refused", c is None and "Bodies shown" in (err or ""))
    c, err, t = await call("place_block", draft=draft, library=lib, blocks=todo, units="in")
    check("all blocks placed in one call", c is not None, err or f"{t:.1f}s")
    if c:
        r = data(c)
        for p in r["placed"]:
            print("    ", p["block"], "->", p.get("view"), p.get("body"), p.get("offset"), "fits", p.get("fits_body"), p["id"])
        after = data((await call("place_block", draft=draft))[0])["blocks"]
        used = {b["block"] for b in todo}
        check("only the used blocks came in", set(after) - set(before) == used - set(before),
              sorted(set(after) - set(before)))
        info = data((await call("get_draft_info", document=draft, include=["blocks"]))[0])
        have = {i["id"] for s in info["sheet_items"] for v in s["view_items"].values() for i in v}
        check("every block is listed inside its view", {p["id"] for p in r["placed"] if p.get("view")} <= have)
    check("library folder unchanged", os.path.getmtime(lib) == mt and sorted(os.listdir(Path(lib).parent)) == beside)
    if os.environ.get("LIVE_PICTURE"):
        c, err, _ = await call("capture_drawing", draft=draft)
        pic = next((x for x in c or [] if getattr(x, "type", "") == "image"), None)
        check("picture", pic is not None, err or "")
        if pic:
            Path(os.environ["LIVE_PICTURE"]).write_bytes(base64.b64decode(pic.data))
    print("FAILED:" if FAILS else "ALL PASS", FAILS or "")
    return 1 if FAILS else 0


if __name__ == "__main__":
    worker.start()
    try:
        code = asyncio.run(asyncio.wait_for(main(), 90))
    finally:
        worker.stop()
    sys.exit(code)
