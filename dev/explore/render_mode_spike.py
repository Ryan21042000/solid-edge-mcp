"""Render-mode spike (display only): read View.RenderModeType, switch to wireframe / VHL / shaded,
SaveAsImage each, restore, and check Dirty before/after. Uses the ACTIVE 3D document.

Run:  solid-edge-mcp\\.venv\\Scripts\\python.exe dev\\explore\\render_mode_spike.py
"""
from __future__ import annotations

import pythoncom
import win32com.client

from solid_edge_mcp.core.safety import DEFAULT_SCRATCH as SCRATCH

MODES = {"wireframe": 1, "vhl": 6, "shaded": 8, "shaded_edges": 11}


def main() -> None:
    pythoncom.CoInitialize()
    app = win32com.client.GetActiveObject("SolidEdge.Application")
    doc = app.ActiveDocument
    print("doc:", doc.Name, "type:", doc.Type, "dirty before:", doc.Dirty)
    v = doc.Windows.Item(1).View
    orig = v.RenderModeType
    print("current RenderModeType:", orig)
    out = SCRATCH / "captures"
    out.mkdir(parents=True, exist_ok=True)
    try:
        for name, val in MODES.items():
            try:
                v.RenderModeType = val
                now = v.RenderModeType
                p = out / f"render_spike_{name}.png"
                v.SaveAsImage(str(p), 1200, 800)
                print(f"  {name:13} set={val} read={now} image={p.exists()} {p}")
            except pythoncom.com_error as e:
                print(f"  {name:13} FAILED hr=0x{e.hresult & 0xFFFFFFFF:08X} {e}")
    finally:
        v.RenderModeType = orig
        print("restored:", v.RenderModeType, "dirty after:", doc.Dirty)


if __name__ == "__main__":
    main()
