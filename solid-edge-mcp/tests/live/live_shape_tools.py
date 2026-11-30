"""Live test of the shape-builder tools (sketch_profile via profile_body, profile_loft, add_rod) through the
seating skill's runner build_piece.py. The spec below is a SYNTHETIC test fixture (simple generic shapes, not a
product design): a crowned soft-ended loft (the skill's "cushion" step -> profile_loft) between two profile bodies,
two rods (one leaning, mirrored). NEW scratch part (offline), checks, then closes the part. NEVER Recompute.
Run: .venv\\Scripts\\python.exe tests\\live\\live_shape_tools.py"""
from __future__ import annotations

import sys
from pathlib import Path

# TEMPORARY (2026-11-30): the seating skill moved to the user's workspace; this test still borrows its runner.
# TODO: give the test its own fixture that calls the tools directly (no dependency on any skill).
SKILL = Path(r"C:\RYAN\Design Engineer\.claude\skills\seating\scripts")
sys.path.insert(0, str(SKILL))
import build_piece  # noqa: E402
import sofa_kit as k  # noqa: E402

FIXTURE = {
    "name": "shape_tools_test", "units": "in", "expected_size": [22, 20, 10],
    "steps": [
        {"tool": "cushion", "name": "CUSHION", "width": 20, "crown": 0.05, "closure": 1.0, "k_min": 0.55,
         "corner": 1.0, "corners": [[0, 4, 1.5], [0, 9, 2.0], [18, 9.5, 2.0], [18, 4, 1.0]],
         "ref_face": [[18, 4], [0, 4]]},
        {"tool": "profile_body", "name": "FRAME R", "mirror_name": "FRAME L", "plane": "right", "start": 10,
         "thickness": 1, "edge_round": 0.4, "round_faces": "end",
         "corners": [[0.5, 3.5, 0.8], [0.5, 7.5, 1.0], [19.5, 7.5, 1.0], [19.5, 3.5, 0.8]]},
        {"tool": "add_rod", "name": "LEG R", "mirror_name": "LEG L", "start": [10.5, 2, 0], "end": [10.5, 2, 3.5],
         "diameter": 1},
        {"tool": "add_rod", "name": "LEAN R", "start": [8, 18, 0], "end": [8, 16.5, 3.5], "diameter": 1},
    ]}
CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, ok, detail))


async def go() -> dict:
    log = await build_piece.build(FIXTURE, None, None)
    doc = log["document"]
    vols, boxes = await k.volumes(doc), await k.boxes(doc)
    check("6 bodies", len(vols) == 6, str(sorted(vols)))
    c = boxes.get("CUSHION")
    check("cushion width ~20 (sides at +-10)", c is not None and abs(c[1][0] - 10.0) < 0.05, str(c))
    check("cushion keeps the profile height (top ~9.4-9.6)", c is not None and 9.2 < c[1][2] < 9.7, str(c))
    check("cushion volume > 0", (vols.get("CUSHION") or 0) > 1e6, str(vols.get("CUSHION")))
    check("frame mirrored to -11..-10", boxes.get("FRAME L", [[0]])[0][0] == -11.0, str(boxes.get("FRAME L")))
    r = log["steps"][1]["result"]
    check("frame outer face rounded", bool(r.get("rounds")) and not r.get("round_errors"), str(r))
    check("leaning rod spans y 16..18.5", abs(boxes["LEAN R"][0][1] - 16.0) < 0.02 and abs(boxes["LEAN R"][1][1] - 18.5) < 0.02,
          str(boxes.get("LEAN R")))
    check("rod mirrored", "LEG L" in vols, str(sorted(vols)))
    await k.call("close_scratch", document=doc, save=False)
    return {"document": doc}


if __name__ == "__main__":
    k.run(go)
    for n, ok, d in CHECKS:
        print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"  ({d})"))
    print(f"{sum(ok for _, ok, _ in CHECKS)}/{len(CHECKS)} passed")
