"""SOFA / upholstered-case builders -> a build_steps STEPS FILE (data only, standard library; no server code).
Design = fill the numbers (inches) from the drawing + references/design-rules.md into a temporary spec kept with
the work; then
    python sofa_kit.py <spec.json> --out <work>\\sofa_steps.json [--only case,arm,legs,glides]
and run it in the part the user's template made:
    build_steps(document=<part>, steps_file=<work>\\sofa_steps.json, units="in", expected_size=[W, D, H])
Rebuild a few bodies: the same file with only=["FRAME", ...]. The spec's "cushions" rows become soft_block steps
(subdivision, via subd_kit.py in this folder); --only without "cushions" leaves them out.

Coordinates (inches, SE axes): X = width, centred on 0; Y = depth, FRONT face of the case at y = 0, back = +y;
Z up, floor 0. Right-plane sketches use (a, b) = (y, z); front-plane (x, z) with offset = -y; top-plane (x, y)
with offset = z (gotchas G16 / G23).

Builders (append steps to a Steps list; sketches are referenced as "$n.profile_id"):
  side_outline(...)          -> the case's SIDE outline (deck, knee, inside-back slope, back top)
  case(S, name, outline, width, shell, ...) -> tight upholstered case: extrude, 1" shell cavity, bottom opening,
                                rounds on chosen outline corners (rounds AFTER the cavity)
  arm_profile(...)           -> FRONT-view outline of a right arm (track / rounded top), smooth-spline ready
  arm(S, name, profile, y0, depth, end_round, mirror_name) -> extrude + end rounds + mirrored left arm
  arm_side(S, ...)           -> track arm from its side outline
  legs(S, ...), glides(S, ...) -> square legs (add_panels + rounds) and glides (cylinder + mirrors)
Rounds and the bottom-opening cut are "optional" steps: a failure is reported, the build goes on.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from subd_kit import cushion_steps  # noqa: E402  (same folder, stdlib only)

IN = 25.4


class Steps(list):
    """build_steps list; add() returns the new step's number (for "$n.profile_id" references)."""

    def add(self, tool: str, **args) -> int:
        self.append({"tool": tool, **args})
        return len(self)


def mm(pts) -> list[list[float]]:
    return [[round(a * IN, 3), round(b * IN, 3)] for a, b in pts]


# ---------- 2D helpers ----------
def signed_area(pts) -> float:
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                     for i in range(len(pts)))


def inset(pts, dist) -> list[tuple[float, float]]:
    """Offset a simple polygon INWARD; dist = one number or one per edge (edge i = pts[i] -> pts[i+1]).
    Miter joins (fine for the case outlines: no edge shorter than the offset)."""
    n = len(pts)
    d = [dist] * n if isinstance(dist, (int, float)) else list(dist)
    s = 1.0 if signed_area(pts) > 0 else -1.0
    lines = []
    for i in range(n):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
        L = math.hypot(bx - ax, by - ay)
        tx, ty = (bx - ax) / L, (by - ay) / L
        nx, ny = -ty * s, tx * s                       # inward normal (left of a CCW edge)
        lines.append(((ax + nx * d[i], ay + ny * d[i]), (tx, ty)))
    out = []
    for i in range(n):
        (p1, t1), (p2, t2) = lines[i - 1], lines[i]
        den = t1[0] * t2[1] - t1[1] * t2[0]
        if abs(den) < 1e-9:                            # collinear neighbours
            out.append(p2)
            continue
        k = ((p2[0] - p1[0]) * t2[1] - (p2[1] - p1[1]) * t2[0]) / den
        out.append((p1[0] + k * t1[0], p1[1] + k * t1[1]))
    return out


def clip_below(pts, z_max: float) -> list[tuple[float, float]]:
    """Keep the part of a polygon with z <= z_max (Sutherland-Hodgman, one horizontal edge)."""
    out = []
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        ina, inb = a[1] <= z_max, b[1] <= z_max
        if ina:
            out.append(a)
        if ina != inb:
            t = (z_max - a[1]) / (b[1] - a[1])
            out.append((a[0] + t * (b[0] - a[0]), z_max))
    return out


def arc(cx, cz, r, a0, a1, n) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def rounded_outline(verts, step: float = 1.0, arc_step: float = 0.3) -> list[tuple[float, float]]:
    """Closed outline from SHARP corner points with a radius each: [((y, z), r), ...] -> points (arcs sampled every
    ~arc_step, straights every ~step) for sketch_from_points(smooth=True): tailored upholstery side profiles
    (waterfall front = big radius, soft crown = a near-straight corner with r 15-25, crease = small concave r).
    Radii are clamped so tangent points stay within half of each edge."""
    n = len(verts)
    P = [v[0] for v in verts]
    arcs = []
    for i in range(n):
        v, r = P[i], verts[i][1]
        a, b = P[i - 1], P[(i + 1) % n]
        u = (a[0] - v[0], a[1] - v[1])
        w = (b[0] - v[0], b[1] - v[1])
        lu, lw = math.hypot(*u), math.hypot(*w)
        u, w = (u[0] / lu, u[1] / lu), (w[0] / lw, w[1] / lw)
        th = math.acos(max(-1.0, min(1.0, u[0] * w[0] + u[1] * w[1])))
        if r <= 0 or th < 1e-3 or abs(th - math.pi) < 1e-4:
            arcs.append([v])
            continue
        d = min(r / math.tan(th / 2), 0.5 * lu, 0.5 * lw)
        r = d * math.tan(th / 2)
        t1, t2 = (v[0] + u[0] * d, v[1] + u[1] * d), (v[0] + w[0] * d, v[1] + w[1] * d)
        bx, by = u[0] + w[0], u[1] + w[1]
        lb = math.hypot(bx, by)
        c = (v[0] + bx / lb * r / math.sin(th / 2), v[1] + by / lb * r / math.sin(th / 2))
        a1 = math.atan2(t1[1] - c[1], t1[0] - c[0])
        a2 = math.atan2(t2[1] - c[1], t2[0] - c[0])
        sweep = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi          # the short way round
        m = max(2, int(abs(sweep) * r / arc_step) + 1)
        arcs.append([(c[0] + r * math.cos(a1 + sweep * k / m), c[1] + r * math.sin(a1 + sweep * k / m))
                     for k in range(m + 1)])
    pts: list[tuple[float, float]] = []
    for i in range(n):
        pts += arcs[i]
        pts += line(arcs[i][-1], arcs[(i + 1) % n][0], step)[1:]
    out = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 0.05:
            out.append(p)
    if math.hypot(out[-1][0] - out[0][0], out[-1][1] - out[0][1]) < 0.05:
        out.pop()
    return out


def line(p, q, step=1.0) -> list[tuple[float, float]]:
    """Points from p to q (p included, q excluded) every ~step: keeps smooth splines straight on long runs."""
    n = max(1, int(math.hypot(q[0] - p[0], q[1] - p[1]) / step))
    return [(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(n)]


# ---------- outlines ----------
def side_outline(depth: float, z_bottom: float, deck_z: float, deck_depth: float, knee_h: float,
                 back_top_z: float, back_angle_deg: float, front_y: float = 0.0,
                 back_bottom_y: float | None = None) -> list[tuple[float, float]]:
    """Case SIDE outline (y, z): front face at front_y from z_bottom up to the deck; deck back to deck_depth; the
    inside back rises vertically by knee_h (cushion zone) then leans back at back_angle_deg (from vertical) up to the
    back top; flat back top to the back face at y = depth (top), down to y = back_bottom_y at the bottom (a LEANING
    back face, a "95 deg" back; default vertical). e.g. 37, 3, 12.25, 26, 6.6, 28, 33 deg, 0.25."""
    y_top = deck_depth + (back_top_z - deck_z - knee_h) * math.tan(math.radians(back_angle_deg))
    return [(front_y, z_bottom), (front_y, deck_z), (deck_depth, deck_z), (deck_depth, deck_z + knee_h),
            (y_top, back_top_z), (depth, back_top_z), (back_bottom_y if back_bottom_y is not None else depth,
                                                      z_bottom)]


def back_face_y(outline, z: float) -> float:
    """y of the case's back face (outline points 5 -> 6) at height z - for arms that follow a leaning back."""
    (y1, z1), (y0, z0) = outline[5], outline[6]
    return y0 + (y1 - y0) * (z - z0) / (z1 - z0)


def arm_profile(x_in: float, width: float, z0: float, z_top: float, top_r: float | None = None,
                top_r_out: float | None = None, inner_flare: float = 0.0, flare_from: float | None = None,
                top_width: float | None = None, foot_inset: float = 0.0, bottom_r: float = 0.25,
                step: float = 1.0) -> list[tuple[float, float]]:
    """FRONT-view outline (x, z) of the RIGHT arm, counter-clockwise, x_in = inner face at the bottom, x_in + width
    = the widest outer point, z0 .. z_top. Styles by parameters:
      TRACK arm: inner_flare 0, top_width = width, top_r small (0.5-1) -> square arm with round top corners.
      ROUND-TOP arm: top_r = width / 2 (default when top_r is None).
      FLARED arm: the inner face is vertical up to flare_from (deck / cushion top) then curves out by
        inner_flare at the top; top_width = the top's width (round top r = top_width / 2); the outer face bulges to
        x_in + width and steps in by foot_inset at the floor. e.g. x_in 23, width 4, z0 3, z_top 24,
        inner_flare 1.6, flare_from 12.4, top_width 2.0, foot_inset 0.6.
    top_r_out = a different outer corner radius (track arms). Dense points so the smooth spline keeps its lines."""
    xi_top = x_in + inner_flare
    tw = top_width if top_width is not None else width - inner_flare
    r_in = min(top_r if top_r is not None else tw / 2, tw / 2)
    r_out = min(top_r_out if top_r_out is not None else r_in, tw - r_in if tw - r_in > 0 else r_in)
    xo_top = xi_top + tw
    zt_in, zt_out = z_top - r_in, z_top - r_out
    ff = flare_from if flare_from is not None else z0

    def xi(z):
        if inner_flare <= 0 or z <= ff:
            return x_in
        return x_in + inner_flare * ((z - ff) / max(zt_in - ff, 1e-6)) ** 1.5

    xo_bot = x_in + width - foot_inset

    def xo(z):
        s = (z - z0) / max(zt_out - z0, 1e-6)
        lin = xo_bot + (xo_top - xo_bot) * s
        mid = xo_bot + (xo_top - xo_bot) * 0.5
        bulge = max(0.0, x_in + width - mid)
        return lin + bulge * math.sin(math.pi * min(max(s, 0.0), 1.0))

    def zs(a, b):
        n = max(2, int(abs(b - a) / step) + 1)
        return [a + (b - a) * i / n for i in range(n)]

    pts: list[tuple[float, float]] = []
    pts += line((x_in + bottom_r, z0), (xo_bot - bottom_r, z0), step)
    pts += arc(xo_bot - bottom_r, z0 + bottom_r, bottom_r, -90, 0, 3)[:-1]
    pts += [(xo(z), z) for z in zs(z0 + bottom_r, zt_out)]
    pts += arc(xo_top - r_out, zt_out, r_out, 0, 90, 8)[:-1]
    if xo_top - r_out > xi_top + r_in + 0.05:
        pts += line((xo_top - r_out, z_top), (xi_top + r_in, z_top), step)
    pts += arc(xi_top + r_in, zt_in, r_in, 90, 180, 8)[:-1]
    pts += [(xi(z), z) for z in zs(zt_in, z0 + bottom_r)]
    pts += arc(x_in + bottom_r, z0 + bottom_r, bottom_r, 180, 270, 3)[:-1]
    # drop near-duplicates (the server drops them anyway)
    out = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 0.05:
            out.append(p)
    return out


# ---------- builders (append steps; mm inside the steps, inches in the API) ----------
def case(S: Steps, name: str, outline, width: float, shell: float = 1.0, bottom_skin: float = 0.5,
         opening: float | None = None, rounds: dict[int, float] | None = None,
         side_walls: bool = True, cavity_top: float | None = None) -> None:
    """Tight upholstered case from its SIDE outline (y, z inches), extruded symmetric to `width` (centred on x 0).
    Shell: a closed cavity `shell` inside the sides / front / back / top and `bottom_skin` above the bottom, cut
    from x -(width/2 - shell) over width - 2 shell (fully inside the body: G32). opening = width of the bottom
    opening (sleeper mechanism; None = closed bottom) - a separate cut through the bottom skin. rounds = {outline
    vertex index: radius} on the edges parallel to x at those vertices (after the cavity).
    side_walls=False: no side walls - the cavity runs through the full width (the ARMS close the sides; e.g. a
    sleeper opening is the full 78" between the arms). cavity_top = clip the cavity at that height (with no side
    walls: 1" below the ARM TOP, so the back rising above the arms stays closed at its ends)."""
    cav_x0, cav_w = ((width / 2 - shell), width - 2 * shell) if side_walls else (width / 2 + 0.1, width + 0.2)
    S.add("add_body", name=name)
    p = S.add("sketch_from_points", plane="right", points=mm(outline), smooth=False, label=f"{name} outline")
    S.add("extrude", profile_id=f"${p}.profile_id", distance=width * IN, direction="symmetric", mode="add",
          label=f"{name} extrude")
    zmin = min(z for _, z in outline)
    n = len(outline)
    d = [bottom_skin if abs(outline[i][1] - zmin) < 1e-6 and abs(outline[(i + 1) % n][1] - zmin) < 1e-6 else shell
         for i in range(n)]
    cav = inset(outline, d)
    if cavity_top is not None:
        cav = clip_below(cav, cavity_top)
    if signed_area(cav) < 0:                      # draw it CCW too (G32 safety even without the fix loaded)
        cav = cav[::-1]
    p = S.add("sketch_from_points", plane="right", points=mm(cav), smooth=False, offset=-cav_x0 * IN,
              label=f"{name} cavity")
    S.add("extrude", profile_id=f"${p}.profile_id", distance=cav_w * IN, direction="normal", mode="cut",
          cut_bodies=[name], label=f"{name} cavity cut")
    if opening:
        bot = sorted(y for y, z in cav if abs(z - (zmin + bottom_skin)) < 1e-3)
        if side_walls:
            w = min(opening, width - 2 * shell)
        else:                                      # full width: cut past both sides (no slivers)
            w = width + 0.2 if opening >= width - 0.5 else opening
        rect = [(-w / 2, bot[0]), (w / 2, bot[0]), (w / 2, bot[-1]), (-w / 2, bot[-1])]
        p = S.add("sketch_from_points", plane="top", points=mm(rect), smooth=False, offset=(zmin - 0.25) * IN,
                  label=f"{name} opening")
        # G32: RPC_E_SERVERFAULT can still apply the cut -> optional; check the volume afterwards
        S.add("extrude", profile_id=f"${p}.profile_id", distance=(bottom_skin + 0.5) * IN, direction="normal",
              mode="cut", cut_bodies=[name], optional=True, label=f"{name} opening cut")
    for i, rad in (rounds or {}).items():
        y, z = outline[i]
        S.add("add_round", body=name, radius=rad * IN, parallel_to="x",
              within_bbox_min=[-(width / 2 + 0.5) * IN, y * IN - 5, z * IN - 5],
              within_bbox_max=[(width / 2 + 0.5) * IN, y * IN + 5, z * IN + 5], dry_run=False, optional=True,
              label=f"{name} round {i}")


def arm(S: Steps, name: str, profile, y0: float, depth: float, end_round: float = 0.25,
        mirror_name: str | None = None) -> None:
    """Arm from its FRONT-view outline (x, z inches; smooth closed spline), extruded from y0 back by depth, both
    end edges rounded, mirrored on the right plane (x = 0) to `mirror_name`."""
    S.add("add_body", name=name)
    p = S.add("sketch_from_points", plane="front", points=mm(profile), smooth=True, offset=-y0 * IN,
              label=f"{name} profile")
    S.add("extrude", profile_id=f"${p}.profile_id", distance=depth * IN, direction="reverse", mode="add",
          label=f"{name} extrude")
    xs, zs = [a for a, _ in profile], [b for _, b in profile]
    for y in (y0, y0 + depth):
        S.add("add_round", body=name, radius=end_round * IN,
              within_bbox_min=[min(xs) * IN - 2, y * IN - 1, min(zs) * IN - 2],
              within_bbox_max=[max(xs) * IN + 2, y * IN + 1, max(zs) * IN + 2], dry_run=False, optional=True,
              label=f"{name} end round y {y}")
    if mirror_name:
        S.add("mirror_body", body=name, new_name=mirror_name, plane="right")


def arm_side(S: Steps, name: str, outline_yz, x_in: float, width: float, top_r: float = 0.75,
             front_r: float = 0.5, mirror_name: str | None = None) -> None:
    """TRACK arm from its SIDE outline (y, z inches - e.g. front, top, a back that leans with the case), extruded
    from x_in outward by width; the vertical FRONT edges rounded by front_r, then every TOP edge by top_r (one
    round: rounded track-arm top); mirrored on the right plane to `mirror_name`."""
    S.add("add_body", name=name)
    p = S.add("sketch_from_points", plane="right", points=mm(outline_yz), smooth=False, offset=x_in * IN,
              label=f"{name} outline")
    S.add("extrude", profile_id=f"${p}.profile_id", distance=width * IN, direction="normal", mode="add",
          label=f"{name} extrude")
    ys, zs = [a for a, _ in outline_yz], [b for _, b in outline_yz]
    y_front, z_top = min(ys), max(zs)
    if front_r:
        S.add("add_round", body=name, radius=front_r * IN, parallel_to="z",
              within_bbox_min=[x_in * IN - 2, y_front * IN - 2, min(zs) * IN - 2],
              within_bbox_max=[(x_in + width) * IN + 2, y_front * IN + 2, z_top * IN + 2], dry_run=False,
              optional=True, label=f"{name} front round")
    if top_r:
        S.add("add_round", body=name, radius=top_r * IN,
              within_bbox_min=[x_in * IN - 2, min(ys) * IN - 2, z_top * IN - 2],
              within_bbox_max=[(x_in + width) * IN + 2, max(ys) * IN + 2, z_top * IN + 2], dry_run=False,
              optional=True, label=f"{name} top round")
    if mirror_name:
        S.add("mirror_body", body=name, new_name=mirror_name, plane="right")


def legs(S: Steps, x_out: float, y_front: float, y_back: float, size: float, z0: float, z1: float,
         corner_r: float = 0.1, names=("LEG FL", "LEG FR", "LEG BL", "LEG BR")) -> None:
    """4 square legs size x size from z0 (top of the glide) to z1 (case bottom). x_out = the legs' OUTER face
    (+-x_out), y_front = front face of the front legs, y_back = back face of the back legs."""
    xs = (-x_out, x_out - size)
    ys = (y_front, y_back - size)
    panels = [{"name": n, "x": xs[i % 2], "y": ys[i // 2], "z": z0, "width": size, "depth": size,
               "height": z1 - z0} for i, n in enumerate(names)]
    S.add("add_panels", panels=panels, units="in", label="legs")
    if corner_r:
        for n in names:
            S.add("add_round", body=n, radius=corner_r * IN, parallel_to="z", dry_run=False, optional=True)


def glides(S: Steps, x_c: float, y_front_c: float, y_back_c: float, dia: float = 0.68, h: float = 0.2) -> None:
    """Round glides (cylinders) under the 4 legs: centres (+-x_c, y_front_c / y_back_c)."""
    S.add("add_body", name="GLIDE FL")
    p = S.add("sketch_circle", plane="top", cx=-x_c * IN, cy=y_front_c * IN, diameter=dia * IN,
              offset=0.0)
    S.add("extrude", profile_id=f"${p}.profile_id", distance=h * IN, direction="normal", mode="add")
    mid = (y_front_c + y_back_c) / 2 * IN
    S.add("mirror_body", body="GLIDE FL", new_name="GLIDE FR", plane="right")
    S.add("mirror_body", body="GLIDE FL", new_name="GLIDE BL", plane="front", at=mid, units="mm")
    S.add("mirror_body", body="GLIDE FR", new_name="GLIDE BR", plane="front", at=mid, units="mm")


PARTS = ("case", "arm", "arm_side", "legs", "glides", "cushions")


def build_sofa(spec: dict, parts=PARTS) -> tuple[Steps, dict]:
    """Whole sofa from a spec (inches): case, arms (arm = front-profile arm, arm_side = track arm from its side
    outline following the case's back), legs, glides, cushion rows (soft_block steps from subd_kit)
    -> (steps, info)."""
    S, info = Steps(), {}
    c = spec["case"]
    outline = side_outline(**c["outline"])
    info["case_outline"] = [[round(a, 3), round(b, 3)] for a, b in outline]
    if "case" in parts:
        case(S, c.get("body", "FRAME"), outline, c["width"], c.get("shell", 1.0), c.get("bottom_skin", 0.5),
             c.get("opening"), {int(k): v for k, v in c.get("rounds", {}).items()}, c.get("side_walls", True),
             c.get("cavity_top"))
    if "arm" in spec and "arm" in parts:
        a = spec["arm"]
        arm(S, a.get("body", "RIGHT ARM"), arm_profile(**a["profile"]), a["y0"], a["depth"],
            a.get("end_round", 0.25), a.get("mirror", "LEFT ARM"))
    if "arm_side" in spec and "arm_side" in parts:
        a = spec["arm_side"]
        z0, zt, yf = a["z0"], a["z_top"], a["y_front"]
        ol = a.get("outline") or [(yf, z0), (yf, zt), (back_face_y(outline, zt), zt), (back_face_y(outline, z0), z0)]
        info["arm_outline"] = [[round(p[0], 3), round(p[1], 3)] for p in ol]
        arm_side(S, a.get("body", "RIGHT ARM"), ol, a["x_in"], a["width"], a.get("top_r", 0.75),
                 a.get("front_r", 0.5), a.get("mirror", "LEFT ARM"))
    if "legs" in spec and "legs" in parts:
        legs(S, **spec["legs"])
    if "glides" in spec and "glides" in parts:
        glides(S, **spec["glides"])
    if spec.get("cushions") and "cushions" in parts:
        S.extend(cushion_steps(spec["cushions"]))   # soft_block steps (subdivision, ~10 s each)
    S.add("show_sketches", visible=False, label="hide sketches")
    return S, info


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Sofa spec (inches) -> build_steps steps file.")
    ap.add_argument("spec")
    ap.add_argument("--out", required=True, help="steps file to write (.json)")
    ap.add_argument("--only", help="comma list of parts: " + ",".join(PARTS))
    args = ap.parse_args()
    sp = json.loads(Path(args.spec).read_text(encoding="utf-8-sig"))
    steps, meta = build_sofa(sp, tuple(args.only.split(",")) if args.only else PARTS)
    Path(args.out).write_text(json.dumps({"steps": steps}), encoding="utf-8")
    print(json.dumps({"file": str(Path(args.out).resolve()), "steps": len(steps),
                      "expected_size": sp.get("expected_size"), **meta}, indent=1))
