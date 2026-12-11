"""Loft ONE upholstery body through a sections JSON (from sections_kit.save): writes a build_steps STEPS FILE
(data only, standard library; no server code). The solid-edge server then runs it in one call:
    build_steps(document=<part>, steps_file=<out>.json)
Sections x points never go through the chat (40 sections x 72 points ~ 70k tokens per body).

  python loft_sections.py --sections f.json --key seat --body "SEAT CUSHION" --out <work>\\seat_steps.json
      [--into] [--split N | --split none] [--tip F] [--diagnose]
 --into      add to the EXISTING body --body (else add_body first)
 --split     split index for every section (default: each section's "split", else half the points);
             "none" = single closed splines (fine for convex cushion sections, folds on deep U sections)
 --tip F     two-stage loft for very thin closures (a closure past f ~0.995 fails as ONE loft although every pair
             lofts): main loft through the sections with f <= F, then each end's sections with f >= F lofted INTO the
             body (one loft per end). If an end loft fails, write that end as pairs with --tip-pairs.
 --tip-pairs same as --tip but each end as neighbouring PAIRS lofted into the body (the fallback).
 --diagnose  instead of the body: every neighbouring PAIR lofted into its own body "PAIR i" - run it in a NEW
             scratch part with build_steps(..., stop_on_error=false); the failed steps name the failing pairs.
Prints a short JSON summary (file, steps, sections)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def split_of(sec: dict, mode):
    if mode == "none":
        return None
    if mode is not None:
        return [int(mode)]
    if isinstance(sec.get("split"), list):          # several anchors (sections_kit.points_anchored)
        return [int(i) for i in sec["split"]]
    return [int(sec.get("split") or len(sec["points_mm"]) // 2)]


def loft_steps(steps: list, secs: list, body: str, into: bool, split, label: str = "") -> None:
    """Append: (add_body), one sketch per section, then the loft referencing those sketches ($n.profile_id)."""
    if not into:
        steps.append({"tool": "add_body", "name": body})
    refs = []
    for i, s in enumerate(secs):
        step = {"tool": "sketch_from_points", "plane": s["plane"], "points": s["points_mm"],
                "offset": s["offset_mm"], "smooth": True, "label": f"{label or body} section {i + 1}/{len(secs)}"}
        sp = split_of(s, split)
        if sp is not None:
            step["split_at"] = sp
        steps.append(step)
        refs.append(f"${len(steps)}.profile_id")
    loft = {"tool": "loft", "profile_ids": refs, "label": f"{label or body} loft"}
    if into:
        loft["body"] = body
    steps.append(loft)


def build(secs: list, a) -> list:
    steps: list = []
    if a.diagnose:
        for i, (s0, s1) in enumerate(zip(secs, secs[1:])):
            loft_steps(steps, [s0, s1], f"PAIR {i}", False, a.split)
        return steps
    tip = a.tip if a.tip is not None else a.tip_pairs
    main = secs if tip is None else [s for s in secs if s.get("f", 0.0) <= tip + 1e-9]
    loft_steps(steps, main, a.body, a.into, a.split)
    if tip is not None:
        idx = [i for i, s in enumerate(secs) if s.get("f", 0.0) >= tip - 1e-9]
        ends = {"left": [secs[i] for i in idx if i < len(secs) // 2],
                "right": [secs[i] for i in idx if i >= len(secs) // 2]}
        for side, run in ends.items():
            if len(run) < 2:
                continue
            if a.tip_pairs is None:
                loft_steps(steps, run, a.body, True, a.split, f"{a.body} {side} end")
            else:
                for k, (s0, s1) in enumerate(zip(run, run[1:])):
                    loft_steps(steps, [s0, s1], a.body, True, a.split, f"{a.body} {side} end pair {k}")
    return steps


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sections", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--body", required=True)
    p.add_argument("--out", required=True, help="steps file to write (.json)")
    p.add_argument("--into", action="store_true")
    p.add_argument("--split")
    p.add_argument("--tip", type=float)
    p.add_argument("--tip-pairs", type=float)
    p.add_argument("--diagnose", action="store_true")
    args = p.parse_args()
    sections = json.loads(Path(args.sections).read_text(encoding="utf-8-sig"))[args.key]
    out = build(sections, args)
    Path(args.out).write_text(json.dumps({"steps": out}), encoding="utf-8")
    print(json.dumps({"file": str(Path(args.out).resolve()), "steps": len(out), "sections": len(sections),
                      "run": "build_steps(document=<part>, steps_file=<file>"
                             + (", stop_on_error=false)" if args.diagnose else ")")}))
