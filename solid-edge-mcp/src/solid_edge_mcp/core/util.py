"""Small helpers shared by the COM-side modules (all run on the COM worker thread)."""
from __future__ import annotations

import datetime as _dt
from functools import lru_cache
from typing import Any, Callable

import pythoncom
import pywintypes

from .se_install import current as _se_install

SE_PROGRAM = str(_se_install().program_dir)  # C:\Solid Edge 2026\Program here; any installed version


def safe(getter: Callable[[], Any], default: Any = None) -> Any:
    """Read one COM property; one bad property must not fail a whole listing."""
    try:
        return getter()
    except Exception:  # noqa: BLE001
        return default


def plain(value: Any) -> Any:
    """Convert COM values (dates, tuples, COM objects) into JSON-friendly Python."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (pywintypes.TimeType, _dt.datetime)):
        try:
            return value.isoformat()
        except Exception:  # noqa: BLE001
            return str(value)
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    return str(value)


def items(collection: Any):
    """Iterate a 1-based Solid Edge collection."""
    for i in range(1, collection.Count + 1):
        yield collection.Item(i)


@lru_cache(maxsize=1)
def _enum_tables() -> dict[str, dict[int, str]]:
    """All enums from constant.tlb plus framewrk.tlb (which holds ObjectType, e.g. igRefPlane)."""
    tables: dict[str, dict[int, str]] = {}
    for tlb_name in ("constant.tlb", "framewrk.tlb"):
        tlb = pythoncom.LoadTypeLib(SE_PROGRAM + "\\" + tlb_name)
        for i in range(tlb.GetTypeInfoCount()):
            ti = tlb.GetTypeInfo(i)
            attr = ti.GetTypeAttr()
            if attr.typekind != pythoncom.TKIND_ENUM:
                continue
            table = tables.setdefault(ti.GetDocumentation(-1)[0], {})
            for k in range(attr.cVars):
                vd = ti.GetVarDesc(k)
                table.setdefault(vd.value, ti.GetNames(vd.memid)[0])
    return tables


def enum_name(enum: str, value: Any, *fallbacks: str) -> str | None:
    """Reverse-lookup a Solid Edge enum value, trying `fallbacks` enums if not found,
    e.g. enum_name('FeatureTypeConstants', v, 'ObjectType'). Unknown -> str(value)."""
    if value is None:
        return None
    try:
        v = int(value)
    except (TypeError, ValueError):
        return str(value)
    tables = _enum_tables()
    for name in (enum, *fallbacks):
        if v in tables.get(name, {}):
            return tables[name][v]
    return str(v)
