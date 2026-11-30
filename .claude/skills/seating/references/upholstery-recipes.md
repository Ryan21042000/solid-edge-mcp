# Upholstery recipes (Solid Edge 2026, synchronous, solid-edge MCP)

All verified live on a real lounge chair (2026-11-27/28). Server-side details: `dev/docs/gotchas.md` G25, G29, G30.

Contents: 1 planes - 2 spline sections - 3 matching points - 4 shell recipe - 5 cushion recipe - 6 closing ends -
7 lofting and diagnosis - 8 failure catalog - 9 looking at results

## 1. Planes and coordinates

| Section | Plane | Sketch (a, b) | offset_mm |
|---|---|---|---|
| x = const (side profile) | right | (Y, Z) | +x |
| y = const (front view) | front | (X, Z) | **-y** (front-plane offset +d is the plane y = -d) |
| z = const (plan) | top | (X, Y) | +z |

Model: X right, Y back (front = -Y), Z up, mm. Designer STEP (SolidWorks, Y up) maps as SE (x, y, z) =
(X, -Z, Y). Extrude "symmetric" distance is the TOTAL thickness.

## 2. Smooth sections

- `sketch_from_points(smooth=true)` -> `BSplineCurves2d.AddByPointsWithCloseOption(4, n, pts, True)`: one closed
  C2 curve through the points - no facets. Polygons (smooth=false) give facets: never for upholstery.
- 72 points per section (two halves of 36) is plenty for 30-40 sections per body; lofts take 5-9 s.
- Adaptive spacing (`resample_adaptive`, each radian of turn counts like 12 mm): the spline follows rim tips and
  tight rounds without wiggles on long flat runs.
- Round to 0.01 mm, never coarser: with 0.1 mm rounding, points stacked near a sharp turn became duplicates; the
  server drops duplicates and the split index shifted (`sections_kit._spread` moves such points apart).
- A B-spline's keypoints are its fit points: the end of an n-point spline is keypoint n-1.

## 3. Matching points (split joints)

- A loft matches sections from their start point by parameter. Deep U sections (a shell with arms) drift
  between sections and FOLD as single closed splines (no solid).
- Fix: give every section the same matching points and split there. Done right: ONE closed spline cut with
  `BSplineCurve2d.SplitAtPoints(x1, y1, x2, y2)` -> two pieces of one curve; SE merges the lofted pieces into one
  smooth face. More cuts: `piece.SplitAtPoint(x, y)` on the piece that holds the point (E_INVALIDARG on the
  others and on the still-closed curve). The server's `split_at` does this and reports "smooth joints"; if a cut
  fails it falls back to open pieces and reports "corner joints".
- Open pieces joined by keypoints loft too, but every joint is a corner -> visible crease lines (seat front,
  shell lip centre in v7).
- Which points: shells - x = 0 crossings (bottom centre, deck centre) via `points_u_split`; side-to-side
  cushions - front-most and back-most points via `points_front_back`.

## 4. Shell recipe (U tub with arms, lofted front to back)

Example numbers (inches, a lounge shell):
- Stations y: -12, -11, -10, -8, -6, -4, -2, 0, 2, 4, 5 ... 13, 13.6, 13.9 (21 main sections; denser where the
  section changes fast: the arm start at the front, the back roll-over).
- Lip thickness: the STEP lip was ~1/2" and sharp. For y <= 4: band of T = 1-1/4" under the deck top and the
  inner walls (`thicken_band` along the upper chain left rim tip -> deck centre -> right rim tip), then
  `round_convex(r = 0.45 T)`.
- Nose (y -12 -> -14): `nose_end(base = y -12 section, c_tip = -14, t_round = T)` with the rim descent measured
  from the STEP's top silhouette (z 361 mm at y -12 -> 312 at -13.97, i.e. the rim keeps falling to the tip).
  14 nose fractions up to f 0.999 -> last cap ~1" x 1/8".
- ONE loft through 35 sections (nose + main) with split at the deck centre: smooth, no hook, no bands.
- Why not the alternatives: 8 pair lofts at the lip -> visible bands; a nose that held the full section height
  and then rounded -> a downward HOOK in side view and a 5"-wide tab; the generated nose must follow the rim.

## 5. Cushion recipe (loose seat / tight back, lofted side to side)

- Right-plane x sections from the STEP every 1" plus extras near tuft grooves (e.g. seat: +-0.4 around the
  centre seam); stop the STEP sections ~1.3" (seat) / 0.8" (back) before the side and close with `pillow_end`.
- Seat front: `bullnose(poly, a_cut = y -12")` replaces the front with a half-ellipse at full local thickness
  (round AND thick front), then `round_convex(3 mm)`.
- Seat ends (v13, best): `pillow_end(base x +-9.6, end +-10.95", fractions = PILLOW_F_FINE up to 0.993,
  k_min 0.04, corner_mm 190)` -> 41 sections, one loft; the side is a curved surface (crown ~1.35" in plan,
  rounded corners), the cap a ~17 mm dot. History: v10 corner 0.08 -> square corners + 306 x 9 mm lens;
  v12 corner_mm 60 -> 224 x 10 mm lens still visible above the low arm front ("has to be round/curve surface").
- Back ends (v13): pillow from x +-6.5 to +-8.4, corner_mm 130 (round pillow corners - 45 was still "tight"),
  fill 40 mm, toward rear, f <= 0.993 -> 35 sections, one loft.
- Back ends: the back's side profile has a deep horizontal tuft-seam notch; at k 0.1-0.14 the notch pinches and
  the loft fails (v10 had to stop at k 0.24). v12: `fill=filled_points(base, 40 mm)` blends the section to its
  notch-free closing by f 0.86, then `corner_mm 45`, `toward (1, 0)` (thin cap against the shell), f <= 0.993
  -> 37 sections, one loft, pillow starts at x 7.2.
- Overall height: the STEP back topped out at 32.22" vs the drawing's 32.00 -> sections compressed about the
  back's bottom (x 0.9856) -> 32.01.
- Keep the STEP's tuft grooves: they read as soft seams (design intent).

## 6. Closing an end without a flat cap

- A loft ends in a planar cap. Make the cap tiny by shrinking the last sections, but shrink them so neighbouring
  sections stay SIMILAR: scale about the section's own mid-line (`midline_scale`), don't offset inward.
  Offsetting eats a cushion's thin rear tail first, the back end jumps (52 mm in one step) and multi-section
  lofts fail even though every pair lofts.
- Thickness factor k = sqrt(1 - f^2) gives an elliptical (round) end in the loft direction; stations
  c = c_base + f (c_end - c_base) with f clustered toward 1 (0.25 ... 0.995).
- k_min: 0.1 for smooth sections, ~0.24 for sections with deep notches.
- Corners: `corner_mm` moves each end of the section length in by corner_mm (1 - sqrt(1 - f^2)) -> elliptical
  corner corner_mm x (c_end - c_base). The old proportional `corner` 0.08 kept the plan square ("edgy").
- Notches: `filled_points(base, r)` (morphological closing, resampled with the same structure) + `fill=` blends
  base -> filled by f = fill_by (0.86) so the notch is gone before the section gets thin.
- The one-loft limit: f ~0.993 / k ~0.12. Past ~0.995 the multi-section loft fails although every pair lofts;
  lofting the tip sections INTO the body (`--tip`) also fails (pairs fail on the boolean with the thin
  geometry). Don't fight the cap - put it where nobody looks: `toward=(da, db)` closes toward that face
  (back: rear (1, 0) works). The seat with `toward=(0, -1)` failed at the two thinnest steps even as pairs
  (bullnose profile) -> mid-line + corner_mm, which moves the lens back behind the arm start.
- The cap only disappears with a BOTH-direction closure: corner_mm ~ half the section length makes the length
  shrink to ~5 % with the thickness (similar shapes, lofts in one go): seat corner_mm 190 -> 17 mm dot;
  165 -> 39 mm (shows the tuft seam's V as a "^" mark). Partial toward-bottom (w 0.6) + corner 190 fails.
- Shell noses close with `nose_end` (plan ellipse + curl flattening + thickness held then rounded).
  NOSE_F (to f 0.999, st_min 0.08) left a 27 x 3 mm cap the user saw; NOSE_F_FINE + st_min 0.03 -> ~12 x 1 mm,
  still one loft (37 sections) because the nose shrinks in BOTH directions (similar shapes).

## 7. Lofting and diagnosis

- One body = one loft whenever possible: a single smooth face, no bands. 35-41 sections are fine.
- Lofts fail SILENTLY (no exception, no body); the server compares volumes and raises "The loft made no solid".
- A failed loft SPENDS the pending AddBody reservation: even a known-good loft into it then fails. Call add_body
  again (the same name works) - `loft_sections.py` does it.
- Diagnosis order (spikes 18-21): (1) `check()` the data; (2) loft every neighbouring pair alone (fresh body
  each) - `--diagnose`; (3) if all pairs pass, grow the run (3, 4, 6 ... sections) to find where it breaks:
  usually the tiniest end sections; make them more similar or stop the closure earlier.
- Don't trust a run of failures that came after a failed loft into the same pending body (spike 18 lesson).
- Volume sanity: a smooth loft of circles reproduces the frustum volume to 0.0 %; spline sections are a slightly
  different curve than polygons (shell -0.3 %).

## 8. Failure catalog (raw results)

| Tried | Result |
|---|---|
| Polygon sections | Facets (v1, "too many facets") |
| Single closed splines on deep U shell sections | Loft makes no solid (fold) |
| Open spline pieces + keypoint relations | Lofts, but crease lines at the joints |
| `Relations2d.AddTangent(c1, c2)` between pieces | com_error -2147220976 on one joint |
| `AddEqualDirection` / `AddTangentEqualCurvature` | Profile solves (End 0), loft makes nothing |
| `SplitAtPoint` on a closed spline | E_INVALIDARG (-2147024809); use SplitAtPoints first |
| `GetClosestPoint` on a spline piece | E_UNEXPECTED (-2147418113) |
| Spline end keypoint index 1 | Profile.End -103 (use n-1) |
| Lofted SURFACE + bounded caps | Surface is ordered (mode 2); caps E_NOINTERFACE |
| Round on a single closed-spline cap edge | Fails |
| Round R15 on a 2-piece seat cap at a clear angle | Works, but reads as a flat panel with a rounded border ("worse") |
| Round R2 on a thin pillow lens cap | "Works", volume -1,019,077 mm3 (4 %), no visible change: untrusted |
| Cushion lofted front to back | Flat front panel / line across the seat front |
| 8 pair lofts for the shell lip | Bands at the lip |
| Nose holding full height then rounding | Hook in side view + 5" tab |
| Offset (buffer) domes for cushion sides | Multi-section loft fails; pairs pass |
| Pillow sides down to k 0.1 on a notched back | Fails; k_min 0.24 works; with `fill` k 0.12 works |
| Pillow sides past f 0.995 (k < 0.1), mid-line or corner_mm | One loft fails, every pair lofts |
| Thin tip sections lofted INTO the existing body (`--tip`) | Most pairs fail (boolean on thin geometry) |
| Seat pillow `toward` bottom (bullnose profile) | Thinnest 2 pairs fail even alone; to f 0.985 fails too |
| Seat toward-bottom partial (w 0.6) + corner_mm 190 | Fails (w 0.6 with corner 60 / 100 lofts, lens remains) |
| Seat mid-line, corner_mm 60 / 100 / 120 | Lofts; lens 224 / 154 / 119 mm still visible |
| Loft that RAISES (0x80004005) instead of failing silently | Also spends the pending body (server clears it now) |
| delete_body on a multi-feature loft body | 2 features stay, 3 become Face Sets, body keeps its volume |

## 9. Looking at results

- capture_view view="current", fit=false = exactly what the user sees. For studying, full views (front, right,
  dimetric, fit=true) are allowed; the camera is restored. Look at: the cushion sides, the front corners, the
  nose tip, the back's top and sides - that is where flat patches and edges hide.
- Section plots (`sections_kit.plot`) before every SE run: order, start dots, shape changes between neighbours.
