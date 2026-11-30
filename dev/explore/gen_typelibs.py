"""Phase 0 exploration: generate pywin32 makepy wrappers from Solid Edge .tlb files.

Read-only. Does NOT connect to a running Solid Edge session; it only loads the
type libraries from disk and writes Python wrapper modules into gencache.
"""
from __future__ import annotations

import inspect
import os
import sys

import pythoncom
from win32com.client import gencache

SE_PROGRAM = r"C:\Solid Edge 2026\Program"
TLBS = [
    "framewrk.tlb",   # SolidEdgeFramework: Application, Documents, Windows, Variables
    "fwksupp.tlb",    # SolidEdgeFrameworkSupport: 2D geometry, dimensions, relations
    "Part.tlb",       # SolidEdgePart: PartDocument, Models, features, RefPlanes
    "assembly.tlb",   # SolidEdgeAssembly: Occurrences, Relations3d
    "draft.tlb",      # SolidEdgeDraft: Sheets, DrawingViews, PartsLists
    "constant.tlb",   # SolidEdgeConstants: all enums
    "geometry.tlb",   # SolidEdgeGeometry: Body, Faces, Edges, Vertices
]


def main() -> None:
    print("gencache path:", gencache.GetGeneratePath())
    for name in TLBS:
        path = os.path.join(SE_PROGRAM, name)
        tlb = pythoncom.LoadTypeLib(path)
        attr = tlb.GetLibAttr()
        guid, lcid, major, minor = str(attr[0]), attr[1], attr[3], attr[4]
        lib_name = tlb.GetDocumentation(-1)[0]
        mod = gencache.EnsureModule(guid, lcid, major, minor)
        classes = [n for n, o in inspect.getmembers(mod, inspect.isclass)]
        consts = len(getattr(mod, "constants").__dict__) if hasattr(mod, "constants") else 0
        print(f"{name:14} {lib_name:28} {guid} v{major}.{minor} "
              f"classes={len(classes):4} constants={consts:5} -> {mod.__file__}")


if __name__ == "__main__":
    sys.exit(main())
