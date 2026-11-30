"""Phase 0 exploration: read-only attach probe.

Reads ONLY: Application.Version, Documents.Count, and per-document Name/Type/ReadOnly.
Calls nothing that computes, saves, or changes state.
"""
from __future__ import annotations

import pythoncom
import win32com.client
from win32com.client import gencache

pythoncom.CoInitialize()
try:
    raw = win32com.client.GetActiveObject("SolidEdge.Application")
    print("GetActiveObject ->", type(raw))
    app = gencache.EnsureDispatch(raw)  # wrap the *existing* instance with makepy classes
    print("EnsureDispatch(existing) ->", type(app))
    print("Version:", app.Version, "| Visible:", app.Visible, "| Interactive:", app.Interactive)
    print("DelayCompute:", app.DelayCompute, "| ScreenUpdating:", app.ScreenUpdating,
          "| DisplayAlerts:", app.DisplayAlerts)
    docs = app.Documents
    print("Documents.Count:", docs.Count)
    for i in range(1, docs.Count + 1):
        d = docs.Item(i)
        print(f"  [{i}] python type={type(d).__name__}  Name={d.Name!r}  Type={d.Type}  ReadOnly={d.ReadOnly}")
except pythoncom.com_error as e:
    hr, msg, exc, arg = e.args
    print(f"COM error HRESULT=0x{hr & 0xFFFFFFFF:08X} msg={msg} exc={exc} arg={arg}")
finally:
    pythoncom.CoUninitialize()
