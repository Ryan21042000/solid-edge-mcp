"""Live test (0.12.0): every write result carries bodies_now (each body's box after the write), build_steps once at
the end. Online (unsaved new part; close it without saving) or offline (scratch; closed at the end).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_bodies_now.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


def near(a: list[float], b: list[float], tol: float) -> bool:
    return len(a) == len(b) and all(abs(p - q) <= tol for p, q in zip(a, b))


async def main() -> None:
    server.worker.start()
    doc = None
    try:
        info = await call("get_session_info")
        print("environment:", info["environment"])
        # A template in BOTH environments: online, new_part without one only lists the templates.
        np = await call("new_part", template=tc_part_template(), name="bodies_now")
        doc = np["document"]
        r = await call("add_body", document=doc, name="Side")
        r = await call("add_panel", document=doc, x_mm=0, y_mm=0, z_mm=0, width_mm=19, depth_mm=300, height_mm=900)
        bn = r.get("bodies_now", {})
        check("add_panel result has bodies_now in mm", bn.get("units") == "mm" and "Side" in bn, json.dumps(bn))
        check("Side box", near(bn.get("Side", []), [0, 0, 0, 19, 300, 900], 0.11), str(bn.get("Side")))

        r = await call("add_panels", document=doc, units="in",
                       panels=[{"name": "Top", "x": 0, "y": 0, "z": 35.25, "width": 24, "depth": 12, "height": 0.75}])
        bn = r.get("bodies_now", {})
        check("add_panels units=in -> bodies_now in inches", bn.get("units") == "in" and "Top" in bn
              and "Side" in bn, json.dumps(bn))
        check("Top box in inches", near(bn.get("Top", []), [0, 0, 35.25, 24, 12, 36], 0.002), str(bn.get("Top")))

        r = await call("build_steps", document=doc, steps=[
            {"tool": "add_body", "name": "Shelf"},
            {"tool": "add_panel", "x_mm": 19, "y_mm": 0, "z_mm": 400, "width_mm": 500, "depth_mm": 280,
             "height_mm": 19}], check=False)
        bn = r.get("bodies_now", {})
        check("build_steps carries bodies_now once (3 bodies)", {"Side", "Top", "Shelf"} <= set(bn), json.dumps(bn))
        check("steps don't carry bodies_now", all("bodies_now" not in (s.get("result") or {})
                                                   for s in r.get("steps", []) if isinstance(s, dict)))
    finally:
        if doc and not (await call("get_session_info"))["environment"] == "online":
            await call("close_scratch", document=doc)
        server.worker.stop()
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")


if __name__ == "__main__":
    asyncio.run(main())
