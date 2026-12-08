"""Live test (0.11.0): union = combine design bodies into one (Model.Unions.Add, single design body option; spike
dev/explore/union_spike.py). Online (unsaved new part; close it without saving) or offline (scratch; closed at the
end). Usage: .venv\\Scripts\\python.exe tests\\live\\live_union.py"""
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


async def refused(tool: str, **args) -> str:
    try:
        await call(tool, **args)
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e)


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


def P(n: str, x: float, y: float, z: float = 0, w: float = 100, d: float = 50, h: float = 20) -> dict:
    return {"name": n, "x": x, "y": y, "z": z, "width": w, "depth": d, "height": h}


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="union_test")
    doc, env = r["document"], r.get("environment")
    print("part:", doc, env)
    await call("add_panels", document=doc, panels=[
        P("A", 0, 0), P("B", 80, 0), P("C", 0, 100), P("D", 100, 100), P("E", 0, 200), P("F", 150, 200),
        P("G", 0, 300), P("H", 90, 300), P("I", 180, 300), P("CAP", 0, 400, 100, 50, 50, 10), P("Z", 500, 0)])
    await call("add_hollow_profile", document=doc, name="TUBE", kind="tube", axis="z", origin=[0, 400, 0],
               size=[50, 50, 100], wall=5)

    o = await call("union", document=doc, bodies=["A", "B"])
    check("1 overlap A+B: one body, overlap counted once", o["check"] == "ok" and o["volume_after_mm3"] == 180000
          and o["overlap_removed_mm3"] == 20000 and o["pieces"] == 1 and o["result_box"]["size"] == [180, 50, 20]
          and o["remaining_bodies"].count("B") == 0, json.dumps(o)[:300])
    check("2 Z (not listed) untouched", o["other_bodies_changed"] == [] and "Z" in o["remaining_bodies"])

    o = await call("union", document=doc, bodies=["C", "D"], new_name="CD")
    check("3 touching C+D renamed CD", o["check"] == "ok" and o["body"] == "CD" and o["pieces"] == 1
          and o["volume_after_mm3"] == 200000 and "C" not in o["remaining_bodies"], json.dumps(o)[:300])

    o = await call("union", document=doc, bodies=["E", "F"])
    check("4 apart E+F: one body, 2 pieces", o["check"] == "ok" and o["pieces"] == 2
          and o["volume_after_mm3"] == 200000, json.dumps(o)[:300])

    o = await call("union", document=doc, bodies=["G", "H", "I"], units="in")
    check("5 three at once (inch box)", o["check"] == "ok" and o["volume_after_mm3"] == 280000
          and o["merged"] == ["H", "I"] and abs(o["result_box"]["size"][0] - 280 / 25.4) < 1e-3, json.dumps(o)[:300])

    tube = next(b for b in (await call("list_bodies", document=doc))["design_bodies"] if b["name"] == "TUBE")
    o = await call("union", document=doc, bodies=["TUBE", "CAP"])
    check("6 hollow tube + cap (cut feature inside)", o["check"] == "ok" and o["pieces"] == 1
          and abs(o["volume_after_mm3"] - (tube["volume_mm3"] + 25000)) < 0.5, json.dumps(o)[:300])

    e = await call("edit_body", document=doc, body="A", move=[0, 0, 50])
    check("7 a write after union works (edit_body move A)", e["check"] == "ok", json.dumps(e)[:200])

    for label, kw, want in [("8a one body", {"bodies": ["A"]}, "at least 2"),
                            ("8b unknown body", {"bodies": ["A", "NOPE"]}, "No design body named"),
                            ("8c listed twice", {"bodies": ["A", "a"]}, "listed twice"),
                            ("8d new_name taken", {"bodies": ["A", "Z"], "new_name": "CD"}, "already exists")]:
        msg = await refused("union", document=doc, **kw)
        check(label + " refused", want in msg, msg[:150])

    b = await call("build_steps", document=doc, steps=[{"tool": "union", "bodies": ["A", "Z"], "label": "A+Z"}])
    check("9 union inside build_steps", b.get("status", b.get("check")) is not None and "Z" not in
          [x["name"] for x in (await call("list_bodies", document=doc))["design_bodies"]], json.dumps(b)[:300])

    d = await call("check_design", document=doc)
    check("10 check_design runs, no overlaps", d["overlaps"] == [], str(d["overlaps"])[:200])

    if env == "offline":
        await call("close_scratch", document=doc)
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed" + ("" if env == "offline" else "  (online: close the part without saving)"))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
