"""Phase 3 live test through the real tool path (server.mcp.call_tool).

Writes ONLY new files under C:\\SE_MCP_Scratch. Also checks that writes to the user's own
documents are refused. Usage: .venv\\Scripts\\python.exe tests\\live\\live_phase3.py
"""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from _templates import local_part_template  # noqa: E402

PART_TEMPLATE = local_part_template()
results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    txt = r.content[0].text
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return txt


async def expect_refused(_label: str, _tool: str, **args) -> None:
    try:
        await call(_tool, **args)
        results.append((_label, False, "NOT refused"))
    except ToolError as e:
        results.append((_label, "Refused by safety rule" in str(e) or "not a scratch" in str(e), str(e)[:160]))


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))


async def main() -> None:
    session = await call("get_session_info")
    user_docs = [d["full_path"] for d in session["documents"] if not d["in_scratch_folder"]]
    print("user documents (must stay untouched):", user_docs)
    dirty_before = {d["full_path"]: d["dirty"] for d in session["documents"]}

    # 1. safety refusals on the user's own files
    for p in user_docs:
        if "\\" not in p:
            continue                                         # never saved: may be changed (user, 2026-12-01)
        await expect_refused(f"refuse sketch on {Path(p).name}", "sketch_rectangle", document=p, plane="top",
                             x=0, y=0, width=10, height=10)
        await expect_refused(f"refuse property on {Path(p).name}", "set_file_property", document=p,
                             name="X", value="y")
        await expect_refused(f"refuse save on {Path(p).name}", "save_scratch", document=p)

    # 2. no template -> list
    r = await call("new_part")
    check("new_part without template returns list", r.get("needs_template") is True,
          f"{len(r.get('templates', []))} templates")

    # 3. the carcass panel
    panel = (await call("new_part", template=PART_TEMPLATE, name="carcass_panel"))["document"]
    check("new_part in scratch", panel.lower().startswith(r"c:\se_mcp_scratch"), panel)
    # synchronous multi-body workflow (Phase 5): add_body -> sketch -> extrude
    await call("add_body", document=panel, name="PANEL")
    p1 = (await call("sketch_rectangle", document=panel, plane="top", x=0, y=0,
                     width=600, height=450))["profile_id"]
    e1 = await call("extrude", document=panel, profile_id=p1, distance=18, direction="normal", mode="add")
    vol1 = e1["changes"]["created"].get("PANEL", 0)
    check("panel volume 600x450x18", abs(vol1 - 4_860_000) < 0.5, json.dumps(e1["changes"]))

    # rabbet on the inside face (z=18): strip 600 x 6 along the y=450 edge, cut 9 mm back toward -Z
    p2 = (await call("sketch_rectangle", document=panel, plane="top", offset=18, x=0, y=444,
                     width=600, height=6))["profile_id"]
    e2 = await call("extrude", document=panel, profile_id=p2, distance=9, direction="reverse", mode="cut",
                    cut_bodies=["PANEL"])
    ch = e2["changes"]["volume_change_mm3"].get("PANEL", 0)
    check("rabbet removes 600x6x9 = 32,400", abs(ch + 32_400) < 0.5, json.dumps(e2["changes"]))
    size = e2["bodies"][0]["size_xyz_mm"]
    check("rabbet keeps bbox 600x450x18", size == [600.0, 450.0, 18.0], str(size))

    v = await call("set_variable", document=panel, name="PanelThk", value=18, create_if_missing=True)
    check("create variable PanelThk = 18 mm", abs(v["after"]["value"] - 18) < 1e-6, json.dumps(v["after"]))
    v2 = await call("set_variable", document=panel, name="PanelThk", value=19.05)
    check("edit variable to 19.05 mm", abs(v2["after"]["value"] - 19.05) < 1e-6,
          f"{v2['before']['value']} -> {v2['after']['value']} ({v2['after']['display']})")

    fp = await call("set_file_property", document=panel, name="MCP_Test", value="carcass panel 600x450x18")
    check("custom property set + read back", fp["after"] == "carcass panel 600x450x18", json.dumps(fp))

    step = await call("export", document=panel, format="step")
    check("STEP export in scratch\\exports", step["path"].lower().startswith(r"c:\se_mcp_scratch\exports")
          and step["bytes"] > 1000, f"{step['path']} ({step['bytes']} bytes)")
    check("export leaves doc unchanged", step["document_unchanged"] is True, "")
    sv = await call("save_scratch", document=panel)
    check("save_scratch", sv["dirty"] is False, sv["document"])

    # 4. rounds (non-dry) on a separate block
    blk = (await call("new_part", template=PART_TEMPLATE, name="round_test"))["document"]
    await call("add_body", document=blk, name="BLOCK")
    await call("add_panel", document=blk, x_mm=0, y_mm=0, z_mm=0, width_mm=100, depth_mm=100, height_mm=18)
    dry = await call("add_round", document=blk, body="BLOCK", radius=5, parallel_to="z")
    check("round dry run finds 4 vertical edges", dry["edge_count"] == 4 and dry["dry_run"],
          f"{dry['edge_count']} edges")
    rd = await call("add_round", document=blk, body="BLOCK", radius=5, parallel_to="z", dry_run=False)
    exp_removed = 4 * (25 - math.pi * 25 / 4) * 18
    got = -rd["changes"]["volume_change_mm3"].get("BLOCK", 0)
    check(f"round removes {exp_removed:.3f} mm3", abs(got - exp_removed) < 0.01, f"removed={got}")
    mp = await call("get_mass_properties", document=blk)
    check("mass props on new part don't crash", mp["status"] in ("not_computed", "up_to_date", "out_of_date"),
          f"status={mp['status']}")

    # 5. export from a user doc (reads it, writes a copy into scratch) must leave it unchanged
    parts = [p for p in user_docs if p.lower().endswith(".par")]
    if parts:
        ux = await call("export", document=parts[0], format="step")
        check(f"export user part {Path(parts[0]).name} unchanged", ux["document_unchanged"] is True, ux["path"])

    # 6. clean up scratch docs except the panel
    session = await call("get_session_info")
    for d in session["documents"]:
        if d["in_scratch_folder"] and d["full_path"] != panel:
            await call("close_scratch", document=d["full_path"])
    session = await call("get_session_info")
    for d in session["documents"]:
        if d["full_path"] in dirty_before:
            check(f"user doc {d['name']} dirty flag unchanged", d["dirty"] == dirty_before[d["full_path"]], "")
    print("open docs now:", [d["name"] for d in session["documents"]])


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    except Exception as e:  # noqa: BLE001
        results.append(("test run completed", False, f"{type(e).__name__}: {e}"))
    finally:
        server.worker.stop()
        print("\n=== RESULTS")
        for label, ok, detail in results:
            print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""))
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
