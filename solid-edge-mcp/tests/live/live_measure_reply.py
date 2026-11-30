"""READ-ONLY: measure_bodies `reply` (the user's short W/D/H table) on every open part, in and mm.
Also checks the formatter on fixed values. Usage: .venv\\Scripts\\python.exe tests/live/live_measure_reply.py"""
from __future__ import annotations

import sys
from pathlib import Path


from solid_edge_mcp.se import design  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

PART_TYPE = 1  # igPartDocument


def offline_checks() -> list[tuple[str, bool]]:
    r = design.size_reply([53.9998, 18.0, 31.9995], "in", ["LEVELERS"])
    return [
        ("fraction + decimal when not exact", '| **Width (X)** | **54"** (53.9998") |' in r),
        ("fraction only when exact", '| **Depth (Y)** | **18"** |' in r),
        ("hidden line", r.endswith("Hidden, skipped: LEVELERS")),
        ("mm plain value", "| **Height (Z)** | **812.8 mm** |" in design.size_reply([1371.6, 457.2, 812.8], "mm")),
        ("nothing measured", design.size_reply(None, "in").startswith("No bodies measured")),
    ]


def run(app) -> list[tuple[str, str]]:
    out = []
    for d in items(app.Documents):
        if safe(lambda: d.Type) != PART_TYPE:
            continue
        for units in ("in", "mm"):
            out.append((f"{d.Name} [{units}]", design.measure_bodies(d, units)["reply"]))
    return out


if __name__ == "__main__":
    checks = offline_checks()
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    w = ComWorker()
    w.start()
    try:
        for title, reply in w.submit(run).result():
            print(f"\n--- {title}\n{reply}")
    finally:
        w.stop()
    print(f"\n{sum(ok for _, ok in checks)}/{len(checks)} offline checks passed")
