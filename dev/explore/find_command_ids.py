"""Read-only: list members of an enum in Solid Edge's constant.tlb whose names match a pattern.
Run: .venv\\Scripts\\python.exe explore\\find_command_ids.py PartCommandConstants Break"""
import re
import sys

import pythoncom

ENUM, PAT = sys.argv[1], re.compile(sys.argv[2], re.I)
tlb = pythoncom.LoadTypeLib(r"C:\Solid Edge 2026\Program\constant.tlb")
for i in range(tlb.GetTypeInfoCount()):
    name = tlb.GetDocumentation(i)[0]
    if name != ENUM:
        continue
    ti = tlb.GetTypeInfo(i)
    attr = ti.GetTypeAttr()
    for k in range(attr.cVars):
        vd = ti.GetVarDesc(k)
        nm = ti.GetNames(vd.memid)[0]
        if PAT.search(nm):
            print(nm, vd.value)
