"""Trace a closed outline from a drawing view (PDF page or image) into points in real units.

Pure numpy / pillow / pypdfium2, no COM and no Solid Edge (used by tools/trace.py in a thread). The heavy
libraries are imported by the submodules only, so importing this package stays cheap.
Design: dev/docs/specs/2026-12-17-trace-outline-design.md."""
from __future__ import annotations


class TraceError(ValueError):
    """A trace that can't be done; the message says why and what to change."""
