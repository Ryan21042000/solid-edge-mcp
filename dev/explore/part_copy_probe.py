"""Spike 2026-12-04: Part Copy through the API (the user's standard parts live in the Teamcenter library and are
inserted with Home > Clipboard > Part Copy). Questions:
  1. Does Models.AddCopiedPart(<file>) work in a synchronous multi-body part, and what does it make (a new design
     body? its name, box, volume; the CopiedPart feature: FileName, IsUpToDate, Status)?
  2. Does it accept a Teamcenter file by its SEEC cache path (the file SE downloaded when it was last opened)?
  3. Can the copied body then be placed (edit_body move) and renamed with the server's tools?
The source files are only READ. The target is a new UNSAVED part (online) that the user closes.
No SolidEdgeTCE / SEEC / BIDM access (hard ban): nothing here searches or downloads from Teamcenter.
Usage: solid-edge-mcp\\.venv\\Scripts\\python.exe dev\\explore\\part_copy_probe.py"""
from __future__ import annotations

import asyncio
import json
import time

from solid_edge_mcp import server
from solid_edge_mcp.app import _scratch_doc, worker
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se import design, part

LOCAL = r"C:\SE_MCP_Scratch\20261202_164627_steering_wheel_test.par"
TC_CACHED = (r"C:\Users\tadoan\AppData\Roaming\Siemens\Solid Edge\SEEC\tc_server\tadoan\Default"
             r"\3164004.par")


async def call(tool: str, **args):
    try:
        r = await server.mcp.call_tool(tool, args)
    except Exception as e:  # noqa: BLE001
        return {"ERROR": f"{e!r:.400}"}
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def boxes(doc) -> dict:
    return {n: ([round(v, 2) for v in mn], [round(v, 2) for v in mx], round(vol))
            for n, (mn, mx, vol) in design._all_boxes(doc).items()}


def copied_info(m) -> list[dict]:
    out = []
    cps = safe(lambda: m.CopiedParts)
    if cps is None:
        return [{"CopiedParts": "n/a"}]
    for cp in items(cps):
        out.append({k: safe(lambda k=k: getattr(cp, k)) for k in
                    ("Name", "DisplayName", "FileName", "IsUpToDate", "IsBroken", "MergeIntoSingleBody",
                     "LinkMaterial", "ModelingModeType", "Visible")})
    return out


def copy_one(app, document: str, src: str, label: str) -> dict:
    doc = _scratch_doc(app, document)
    res: dict = {"source": src}
    before_models = doc.Models.Count
    before = boxes(doc)
    t0 = time.perf_counter()
    try:
        with quiet_alerts(app):
            m = doc.Models.AddCopiedPart(src)
        res["call"] = f"ok {time.perf_counter() - t0:.2f}s"
    except Exception as e:  # noqa: BLE001
        res["call"] = f"ERROR {e!r:.400}"
        return res
    res["models_count"] = f"{before_models} -> {doc.Models.Count}"
    res["returned_body_name"] = safe(lambda: m.BodyName)
    res["returned_has_body"] = safe(lambda: m.Body) is not None
    after = boxes(doc)
    res["new_bodies"] = {n: v for n, v in after.items() if n not in before}
    res["changed_bodies"] = {n: v for n, v in after.items() if n in before and before[n] != v}
    res["copied_parts_on_returned_model"] = copied_info(m)
    res["copied_parts_on_all_models"] = {safe(lambda mm=mm: mm.BodyName): copied_info(mm)
                                         for mm in items(doc.Models)
                                         if safe(lambda mm=mm: mm.CopiedParts.Count)}
    return res


async def main() -> None:
    out: dict = {}
    r = await call("new_part", template=r"Company\CompanyPart.par", name="part_copy_probe")
    out["new_part"] = r
    doc_name = r.get("document") or r.get("name") or r.get("full_path")
    out["A_local"] = await worker.run(lambda app: copy_one(app, doc_name, LOCAL, "A"))
    out["B_teamcenter_cache"] = await worker.run(lambda app: copy_one(app, doc_name, TC_CACHED, "B"))
    lb = await call("list_bodies", document=doc_name)
    out["list_bodies"] = lb
    names = [b.get("name") for b in (lb or {}).get("bodies", [])]
    if names:
        last = names[-1]
        out["rename"] = await call("rename_body", document=doc_name, old_name=last, new_name="STD_PART")
        out["move"] = await call("edit_body", document=doc_name, body="STD_PART", units="mm", move=[200.0, 0, 0])
        out["move_faces_whole"] = await call("move_faces", document=doc_name, body="STD_PART", whole_body=True,
                                             direction=[0, 1, 0], distance=50.0, units="mm")
    out["final"] = await worker.run(lambda app: boxes(_scratch_doc(app, doc_name)))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
