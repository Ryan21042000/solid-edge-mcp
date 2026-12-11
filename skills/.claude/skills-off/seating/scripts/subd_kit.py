"""Subdivision recipes -> build_steps steps files (DATA ONLY, stdlib; since 2026-11-30 the server has subdivision
tools: subd_start / subd_loop_cut / subd_move / subd_crease / subd_finish / soft_block).
  python subd_kit.py tub --out tub_steps.json [--name "TUB SHELL" --x0 0 --w 720 --d 700 --seat 420 --rim 750
                        --arm 150 --back 150 --floor 40 --tilt 60 --arm-drop 80 --round 90 --front-round 0]          (mm)
  python subd_kit.py cushions <sofa spec.json> --out cushion_steps.json   (the spec's "cushions" rows, inches)
Then: build_steps(document=<part>, steps_file=<out>)   (every step carries its own units).

Method notes (G31 + the skill's subdivision-modeling.md): ALL loops first (exact positions), then LIFT, then TIP
moves (faces, then edges). Soft box cushions = soft_block (support loops, domed top, bulged sides, taper; tilted
/ pitched frames via u_dir / v_dir). Not supported any more: w_rows / extra_v_loops (profile rows failed E_FAIL
from the 3rd row, never resolved).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


# ---------- tub shell (mm) ----------
def tub_steps(name: str = "TUB SHELL", x0: float = 0.0, w: float = 720, d: float = 700, seat: float = 420,
              rim: float = 750, arm: float = 150, back: float = 150, floor: float = 40, tilt: float = 60,
              arm_drop: float = 80, corner_round: float = 90, front_round: float = 0) -> list[dict]:
    """Cube cage w x d x seat -> loops (arm / back bands, floor support loop) -> LIFT the U (back row + both arm
    columns) to the rim -> TIP: back rim rearward (tilt), arm fronts down (arm_drop), back corner edges
    diagonally inward (corner_round = rounder plan); front_round = the FRONT corner edges too (round / barrel plan,
    swivel tub chairs: 110 with corner_round 150). Verified: 720 x 700 x 750 -> 276.0 L, 58 quads."""
    xb = (x0 - w / 2 + arm, x0 + w / 2 - arm)
    yb = (-d / 2 + back, d / 2 - back)
    mm = {"units": "mm"}
    s: list[dict] = [
        {"tool": "subd_start", "center": [x0, 0, seat / 2], "size": [w, d, seat], **mm, "label": f"{name} cage"},
        {"tool": "subd_loop_cut", "axis": "x", "at": list(xb), **mm, "label": "arm loops"},
        {"tool": "subd_loop_cut", "axis": "y", "at": list(yb), **mm, "label": "back loops"}]
    if floor > 0:
        s.append({"tool": "subd_loop_cut", "axis": "z", "at": [floor], **mm, "label": "floor support loop"})
    top = {"z": [seat, seat]}
    s.append({"tool": "subd_move", "mode": "lift", "direction": "z", "distance": rim - seat, **mm,
              "select": [{**top, "y": [yb[1], None]}, {**top, "x": [None, xb[0]]}, {**top, "x": [xb[1], None]}],
              "label": "lift the U to the rim"})
    if tilt:
        s.append({"tool": "subd_move", "direction": "y", "distance": tilt, **mm,
                  "select": [{"z": [rim, rim], "y": [yb[1], None]}], "label": "back rim tilt"})
    if arm_drop:
        s.append({"tool": "subd_move", "direction": "-z", "distance": arm_drop, **mm, "label": "arm fronts down",
                  "select": [{"z": [rim, rim], "y": [None, yb[0]], "x": [None, xb[0]]},
                             {"z": [rim, rim], "y": [None, yb[0]], "x": [xb[1], None]}]})
    if corner_round:
        r = math.sqrt(0.5)
        for sx in (-1, 1):
            xe = x0 + sx * w / 2
            s.append({"tool": "subd_move", "kind": "edges", "direction": [-sx * r, -r, 0], "distance": corner_round,
                      **mm, "select": [{"x": [xe, xe], "y": [d / 2, None]}],
                      "label": f"back corner {'L' if sx < 0 else 'R'} round"})
    if front_round:
        r = math.sqrt(0.5)
        for sx in (-1, 1):
            xe = x0 + sx * w / 2
            s.append({"tool": "subd_move", "kind": "edges", "direction": [-sx * r, r, 0], "distance": front_round,
                      **mm, "select": [{"x": [xe, xe], "y": [None, -d / 2]}],
                      "label": f"front corner {'L' if sx < 0 else 'R'} round"})
    s.append({"tool": "subd_finish", "name": name, "label": name})
    return s


# ---------- soft box cushions (inches) ----------
def cushion(name: str, origin, size, tilt_deg: float = 0.0, loops=(1.0, 1.0, 0.6, 1.0), crown: float = 1.2,
            pitch_deg: float = 0.0, **kw) -> dict:
    """One soft_block step, inches. origin = the box corner at (min x, front/bottom):
    seat (tilt 0): u = +x, v = +y (front -> back), w = +z (crown on top).
    back (tilt t deg leaning back): u = +x, v = up the cushion, w = toward the FRONT (crown on the front face);
    origin = its bottom-REAR corner at min x. pitch_deg: a seat pitched down toward the back.
    size = (U, V, W). loops = (s_u, s_v, s_w_base, s_w_crown) or (s_u, s_v0, s_v1, s_w_base, s_w_crown).
    kw: crown_extra_v0, taper, taper_side ("min" / "max" = the outer side), bulge_u, bulge_v0, bulge_v1."""
    t, p = math.radians(tilt_deg), math.radians(pitch_deg)
    if pitch_deg:
        v = [0.0, round(math.cos(p), 9), round(-math.sin(p), 9)]
    elif tilt_deg:
        v = [0.0, round(math.sin(t), 9), round(math.cos(t), 9)]
    else:
        v = [0.0, 1.0, 0.0]
    lp = list(loops)
    if len(lp) == 4:
        lp = [lp[0], lp[1], lp[1], lp[2], lp[3]]
    step = {"tool": "soft_block", "name": name, "corner": list(origin), "size": list(size), "u_dir": "x",
            "v_dir": v, "loops": lp, "dome": crown, "units": "in", "label": name}
    rename = {"crown_extra_v0": "dome_extra_v0"}
    for k, val in kw.items():
        if k in ("w_rows", "extra_v_loops"):
            raise ValueError(f"{k} is not supported any more (profile rows failed; see the module notes)")
        step[rename.get(k, k)] = val
    return step


def cushion_row(name: str, count: int, x0: float, x1: float, origin_yz, size_vw, tilt_deg: float = 0.0,
                loops=(1.0, 1.0, 0.6, 1.0), crown: float = 1.2, taper: float = 0.0, bulge_u: float = 0.0,
                **kw) -> list[dict]:
    """`count` equal cushions side by side between x0 and x1 (the inside width): names "<name> L/R" (2),
    "L/C/R" (3), "<name> 1..n" (4+), plain name (1). The box is shrunk by bulge_u per side so the bulged sides
    land on the nominal width. taper goes on the OUTER cushions' outer side only."""
    sfx = {1: [""], 2: [" L", " R"], 3: [" L", " C", " R"]}.get(count, [f" {i + 1}" for i in range(count)])
    pitch = (x1 - x0) / count
    out = []
    for i in range(count):
        extra = dict(kw)
        if taper and count > 1 and i in (0, count - 1):
            extra.update(taper=taper, taper_side="min" if i == 0 else "max")
        elif taper and count == 1:
            extra.update(taper=taper)
        out.append(cushion(name + sfx[i], (x0 + i * pitch + bulge_u, *origin_yz), (pitch - 2 * bulge_u, *size_vw),
                           tilt_deg, loops, crown, bulge_u=bulge_u, **extra))
    return out


def cushion_steps(rows: list[dict]) -> list[dict]:
    return [s for row in rows for s in cushion_row(**row)]


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="recipe", required=True)
    t = sub.add_parser("tub")
    t.add_argument("--out", required=True)
    t.add_argument("--name", default="TUB SHELL")
    for k, v in (("x0", 0), ("w", 720), ("d", 700), ("seat", 420), ("rim", 750), ("arm", 150), ("back", 150),
                 ("floor", 40), ("tilt", 60), ("arm-drop", 80), ("round", 90), ("front-round", 0)):
        t.add_argument(f"--{k}", type=float, default=v, help="mm")
    c = sub.add_parser("cushions")
    c.add_argument("spec", help="sofa spec JSON (its 'cushions' rows, inches)")
    c.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.recipe == "tub":
        steps = tub_steps(a.name, a.x0, a.w, a.d, a.seat, a.rim, a.arm, a.back, a.floor, a.tilt, a.arm_drop,
                          getattr(a, "round"), a.front_round)
    else:
        rows = json.loads(Path(a.spec).read_text(encoding="utf-8-sig")).get("cushions", [])
        steps = cushion_steps(rows)
    Path(a.out).write_text(json.dumps(steps, indent=1), encoding="utf-8")
    print(f"{len(steps)} steps -> {a.out}   run: build_steps(document=<part>, steps_file=r\"{Path(a.out).resolve()}\")")


if __name__ == "__main__":
    main()
