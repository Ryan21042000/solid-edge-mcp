"""Phase 0 exploration: dump method/property signatures from Solid Edge type libraries.

Read-only; reads .tlb files from disk, never touches a running session.
Usage: python dump_signatures.py OUT.txt [InterfaceName ...]
With no interface names, dumps every dispatch interface in every library.
"""
from __future__ import annotations

import os
import sys

import pythoncom

SE_PROGRAM = r"C:\Solid Edge 2026\Program"
TLBS = ["framewrk.tlb", "fwksupp.tlb", "Part.tlb", "assembly.tlb", "draft.tlb", "geometry.tlb"]

VT = {getattr(pythoncom, n): n[3:] for n in dir(pythoncom) if n.startswith("VT_") and isinstance(getattr(pythoncom, n), int)}
INVKIND = {1: "", 2: "get ", 4: "put ", 8: "putref "}


def vt_name(tdesc, ti) -> str:
    """Render a TYPEDESC tuple from pythoncom to readable text."""
    if isinstance(tdesc, int):
        return VT.get(tdesc, str(tdesc))
    vt, inner = tdesc
    if vt == pythoncom.VT_PTR:
        return vt_name(inner, ti) + "*"
    if vt == pythoncom.VT_SAFEARRAY:
        return "SAFEARRAY(" + vt_name(inner, ti) + ")"
    if vt == pythoncom.VT_USERDEFINED:
        try:
            return ti.GetRefTypeInfo(inner).GetDocumentation(-1)[0]
        except pythoncom.com_error:
            return "USERDEFINED"
    return VT.get(vt, str(vt))


def param_flags(flags: int) -> str:
    parts = []
    if flags & 1: parts.append("in")
    if flags & 2: parts.append("out")
    if flags & 8: parts.append("retval")
    if flags & 16: parts.append("opt")
    if flags & 32: parts.append("default")
    return ",".join(parts)


def dump_typeinfo(ti, out) -> None:
    attr = ti.GetTypeAttr()
    name = ti.GetDocumentation(-1)[0]
    out.write(f"\n=== {name}  (kind={attr.typekind}, funcs={attr.cFuncs}, vars={attr.cVars})\n")
    for i in range(attr.cFuncs):
        fd = ti.GetFuncDesc(i)
        names = ti.GetNames(fd.memid)
        fname = names[0]
        if fname in ("QueryInterface", "AddRef", "Release", "GetTypeInfoCount",
                     "GetTypeInfo", "GetIDsOfNames", "Invoke"):
            continue
        args = []
        for j, a in enumerate(fd.args):
            pname = names[j + 1] if j + 1 < len(names) else f"arg{j}"
            args.append(f"[{param_flags(a[1])}] {vt_name(a[0], ti)} {pname}")
        ret = vt_name(fd.rettype[0], ti)
        doc = ti.GetDocumentation(fd.memid)[1] or ""
        out.write(f"  {INVKIND.get(fd.invkind, fd.invkind)}{fname}({', '.join(args)}) -> {ret}"
                  + (f"   // {doc}" if doc else "") + "\n")
    for i in range(attr.cVars):
        vd = ti.GetVarDesc(i)
        vname = ti.GetNames(vd.memid)[0]
        val = vd.value if not isinstance(vd.value, int) or True else ""
        out.write(f"  const {vname} = {val}\n")


def main() -> None:
    out_path = sys.argv[1]
    wanted = set(sys.argv[2:])
    with open(out_path, "w", encoding="utf-8") as out:
        for tlb_name in TLBS:
            tlb = pythoncom.LoadTypeLib(os.path.join(SE_PROGRAM, tlb_name))
            out.write(f"\n########## {tlb_name} ({tlb.GetDocumentation(-1)[0]})\n")
            for i in range(tlb.GetTypeInfoCount()):
                ti = tlb.GetTypeInfo(i)
                name = ti.GetDocumentation(-1)[0]
                kind = ti.GetTypeAttr().typekind
                if wanted and name not in wanted:
                    continue
                if kind == pythoncom.TKIND_COCLASS:
                    continue
                # Prefer the dual interface's dispatch view
                if kind == pythoncom.TKIND_DISPATCH:
                    try:
                        ti = ti.GetRefTypeInfo(ti.GetRefTypeOfImplType(-1))
                    except pythoncom.com_error:
                        pass
                dump_typeinfo(ti, out)
    print("wrote", out_path)


if __name__ == "__main__":
    main()
