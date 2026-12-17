# trace_outline - design (2026-12-17)

Approved by the user 2026-12-17; built in server 1.0.3 (plan `dev/docs/plans/2026-12-17-trace-outline.md`).

## Intent
Designers send drawings with free-form ("organic") outlines: stone tops, kidney and pebble tables, curved panels.
Today Claude models them by guessing corners + radii off the picture. The user wants something so that "in the
future when a user needs to work on another organic shape, the MCP / chat panel can help them" (user 2026-12-17).
The user left the form to me ("develop a tool or skill, it's up to you").

`trace_outline` reads one closed outline from a drawing view (PDF page or image) and returns points in real units,
ready for `sketch_from_points(smooth=true)`, plus an overlay picture so Claude (and the user) can see that the
trace sits on the drawing's line.

## Goals
- One call from a drawing view to model-ready points, in any chat that has the server (panel, desktop app, any
  workspace), with or without the design skills.
- Works on both kinds of drawing we get: scanned / raster PDFs and vector CAD PDFs (also plain PNG / JPG files).
- Accurate to drawing precision: about half a pixel of the source (stone scan: 0.05" mean; vector at 300 dpi:
  0.03-0.10" mean).
- Self-checking: overlay image, fit error, and a warning when the two given dimensions disagree with the drawn
  shape (a stretched scan, or dimensions that don't hug the outline).
- Fast: under 2 s per call.

## Non-goals (v1)
- Holes / cutouts inside a shape, open curves, several loops in one call (call it once per outline).
- Hidden parts that are not drawn at all (a hidden part drawn as a dashed line IS in scope, see `hidden`).
- Finding the dimensions or the drawing scale by itself: Claude reads them off the drawing and passes them.
- Reading vector paths exactly from the PDF (see Approaches).
- Building the solid: modeling stays with sketch_from_points / extrude / add_round.

## Anti-goals
- A trace that is silently wrong. Every result carries the overlay and the checks; a failure says why and what to
  change (region, lines, seed).
- Domain words in the tool or the instructions (server-generic rule; guard test).

## Constraints
- Server stays generic: tools + tool-usage instructions only.
- Read-only: never touches Solid Edge or the source file; does not need Solid Edge running. Writes only its
  overlay PNG into `<scratch>\traces\` (like capture_view's captures), in both environments.
- New dependencies pypdfium2, pillow, numpy (the installer already bundles them, pinned in `build_exe.ps1`:
  pypdfium2 5.15.0, pillow 12.2.0, numpy 2.4.6). No scipy / OpenCV.
- Windows, Python 3.11; same pins in pyproject so the dev venv and the bundle match.

## Approaches (chosen by me; the user delegated the choice)
1. **Server tool `trace_outline` (chosen).** Every client of the server gets it; Claude reads its description;
   the overlay comes back inline as an image; unit-tested with the server. Cost: three server dependencies, a
   reconnect / release to ship.
2. Skill script (like casegoods `drawing_read.py`). No release needed, but only where the skills are installed,
   and Claude must find, run and read the script's files.
3. Exact vector reading of PDF path objects. Exact on CAD PDFs, useless on scans, and CAD curves come as many
   fragments to stitch. Dropped: vector pages are rendered at 300 dpi instead (~0.03" per pixel at 1/16 scale)
   so one method covers both.

## What the spike showed (dev/explore/trace_outline_spike.py, 2026-12-17)
| Case | Result |
|---|---|
| Scanned designer spec, stone top 64 3/4 x 36 (150 dpi image) | mean 0.05", max 0.29"; x/y scale 9.373 / 9.378 px/in; built in SE: 64.69 x 35.94, area within 0.2 % |
| Vector, pebble top 41 x 26 | mean 0.04", x/y ratio 1.0004, 0.5 s |
| Vector, pebble top 33 x 24 | mean 0.03", x/y ratio 1.0006 |
| Vector, kidney top 127 x 50 (concave; orange box tangent; split line; subtop dashed line inside) | mean 0.10"; x/y ratio 1.0067 = the DRAWING (its own 127 x 50 box is drawn 2.527:1, not 2.54); built in SE: 126.96 x 50.01, area within 0.02 % |
| Vector, rotated metal top 120 x 48 overlapping a second top | needs bold lines only + enclosed mode + seed; auto angle -9.8 deg; mean 0.10"; x/y ratio 0.99 (blank size 120 x 48 does not hug the shape) |
| Second top partly under the first; its hidden end drawn as a thin long-dash arc among other dashed lines (user: "you still can see the hidden lines of it") | free line-following fails (crossing dashes); a smooth bridge from the two visible ends (leaving along each edge) through 2 rough guide points, then snapped to the thin ink: follows the right arc. 96.8 x 47.2 at the drawing's axis (drawn 95 x 47 1/4, blank 96 x 48). Built in SE with the metal top, both in their drawn positions (39-42 / 33-36) |

Lessons that shape the design:
- Coloured lines (teal dimensions, orange boxes) must be ignored: ink = neutral pixels only (small spread between
  R, G, B). Using plain grey level let a teal dimension line join the outline.
- Coloured items drawn over the black outline leave gaps: try growing the ink (closing gaps) step by step; the final
  position still comes from the raw line, so this costs no accuracy.
- Lines that run out of the shape (extension lines, split lines, leaders) touch the outline: remove thin spurs
  before judging "closed".
- Concave shapes need real contour following (not rays from the centre).
- Bold outlines with thin dashed lines inside: "bold only" mode drops lines thinner than ~3 px.
- Rotated views: forcing the given width/height ratio picks a wrong angle. The smallest bounding rectangle fits a
  roughly symmetric shape (metal top: -9.8 deg = its 120 dimension line) but NOT a tapered one (leather top: smallest
  box at 61 deg, its 95 dimension line at ~46 deg; 4" off in width). The reliable axis is the dimension line itself.
- A hidden part drawn dashed among other dashed lines needs a hint: ink coverage alone prefers the densest lines
  (it hugged a nearby smaller circle). One or two rough points on the right line settle it.
- Lines joining the outline make notches / point clusters: close small notches, clamp outlier refinements, cap the
  curvature weighting of the point spacing.

## The tool
```
trace_outline(source, page=1, region=None, width=None, height=None, scale=None, units="in",
              drawn_angle=0, seed=None, mode="outer", lines="all", points=60)
```
- `source`: full path of a PDF or a PNG / JPG.
- `page`: PDF page, from 1.
- `region`: `[left, top, right, bottom]` as fractions (0-1) of the page as displayed (rotation applied), top-left
  origin: a box just around the outline, leaving out dimension lines and text where possible.
  **Omitted -> preview**: returns the page image with a 10 % grid (labels 0.1 ... 0.9) and no trace, so Claude can
  read the region off it. (Claude often sees the page already; the grid makes the fractions exact.)
  `preview=true` with a region returns that region zoomed with a finer grid (labels in page fractions), for
  picking `seed`, `axis` and `hidden.through` points accurately.
- Scale, one of:
  - `width` and / or `height`: the shape's real extents along the view's horizontal / vertical (after
    `drawn_angle`). One value -> uniform scale. Both -> each axis scaled separately (fits a stretched scan) and the
    x/y mismatch is reported; > 0.5 % adds a warning ("the dimensions may not both touch the outline, or the
    drawing is not to scale: pass only the one you trust").
  - `scale`: the drawing scale, e.g. `"1:16"` or `"3/4\"=1'-0\""` (PDF only: page units are known; an image needs
    width / height).
- `units`: `in` or `mm` for width / height and the output.
- `drawn_angle`: degrees the shape is drawn rotated on the page (counter-clockwise +); the output is rotated back so
  the shape's width runs along the output x axis. `"auto"` = the smallest bounding rectangle, long side horizontal
  (fine for roughly symmetric shapes, wrong for tapered ones); reported as `drawn_angle_deg`.
- `axis`: `[[x1, y1], [x2, y2]]` page fractions of two points along the width dimension line (e.g. its two arrow
  tips): sets `drawn_angle` exactly. Preferred over "auto" whenever the width dimension is drawn at an angle.
- `hidden`: `{"behind": [x, y], "through": [[x, y], ...]}` page fractions: the outline runs behind the shape at
  `behind` (a point inside the covering shape) and its hidden part is drawn as a thin (dashed) line passing near
  the `through` points (1-3 rough points, read off a zoomed preview). The tool finds where the visible outline meets
  the covering shape, bridges the two ends with a smooth curve leaving along each visible edge, picks the bridge
  that passes the `through` points and lies on the most thin ink, snaps it to the line (small steps, gaps
  interpolated) and joins it to the visible outline. Uses `mode="enclosed"`, `lines="bold"` for the visible part.
- `seed`: `[x, y]` page fractions of a point inside the wanted shape, when the region holds more than one.
- `mode`: `outer` (default) = the outside edge of everything enclosed by the outline (lines inside it don't matter);
  `enclosed` = the area around `seed` bounded by lines (one of two overlapping / touching shapes).
- `lines`: `all` (default) or `bold` (ignore thin lines: dashed hidden / centre lines inside a bold outline).
- `points`: 20-200, default 60 (denser where the outline turns).

Returns (JSON + the overlay image):
- `points`: `[[x, y], ...]` in `units`, origin at the centre of the shape's box, x right, y up, counter-clockwise;
  the box is symmetric about 0 (as the spike did). Map to a plane as sketch_from_points documents (top: a = X,
  b = Y).
- `size` [w, h], `area`, `perimeter`, `px_per_unit` [x, y], `xy_scale_ratio` (when both dims given),
  `drawn_angle_deg`, `fit_mean` / `fit_max` (smooth curve through the points vs the dense trace),
  `settings` (darkness threshold, gap closing used), `overlay_path`, `warnings`, `next` (one line:
  sketch_from_points(..., points, smooth=true, units)).
- Failure = ToolError with the reason and the fix: "no closed outline inside the region (the line may have a gap or
  run out of the region): enlarge the region / try lines='bold' / give a seed", "the region cuts the outline",
  "seed is not inside a closed area", "page N does not exist".

## How it works (from the spike)
1. Load: a PDF page (vector or scanned) is rendered at 300 dpi for the region only (pypdfium2 `crop`); a scan
   rendered above its own resolution is just interpolated, and the line-centre step works below a pixel anyway
   (my call). Cap the region at ~12 MP by lowering the dpi. PNG / JPG are used as they are.
2. Ink = neutral dark pixels (max channel < threshold and channel spread small); `lines=bold` keeps lines thicker
   than ~3 px (opening by 1 px).
3. For each setting in order (threshold 100 then 170; gap closing 1, 2, 4, 6, 9 px): fill the outside from the
   region border (run-based connected components, numpy + a small union-find; no per-pixel Python loops), take the
   shape (outer: not-outside; enclosed: free area around the seed), remove thin spurs, keep the main piece; accept
   the first that is closed, > 3 % of the region and clear of the border.
4. Fill holes, close small notches, follow the contour (Moore tracing), and move each contour point to the centre
   of the raw line along the local normal (darkness-weighted); clamp outliers.
4b. `hidden`: trace the covering shape the same way (enclosed, bold, seed = `behind`); the stretch of the outline
   within ~14 px of it is replaced by the snapped bridge (Hermite curve from the two ends, tangent lengths searched
   on a grid, scored by thin-ink coverage minus distance to `through`; then 4 snap passes with windows 6-3 px and
   light smoothing; spike: dev/explore/trace_hidden_spike.py).
5. Rotate (`drawn_angle`), scale (width / height / scale), centre.
6. Resample `points` by arc length with capped curvature weighting; orient counter-clockwise; measure the fit of a
   smooth closed curve through them against the dense trace.
7. Overlay: the region with the traced curve (red) and the points (blue), max 1600 px, saved and returned.

## Where it goes
- `src/solid_edge_mcp/trace/` (pure numpy / pillow, no COM): `load.py` (PDF / image -> region pixels + px per
  paper inch), `outline.py` (ink, labelling, contour, refine, resample, fit), `overlay.py`.
- `tools/trace.py`: the tool, read-only annotation, runs in a thread (`asyncio.to_thread`), not on the COM worker.
- `app.py` INSTRUCTIONS: one line: free-form outline in a drawing -> trace_outline (region from the page; scale from
  the drawn overall dimensions) -> check the overlay -> sketch_from_points(smooth=true).
- pyproject dependencies + dev venv install; `build_exe.ps1` already installs them.
- Skills (tracked, separate commit): casegoods `references/reading-drawings.md` gets one line: organic outline ->
  trace_outline, never corners + radii guessed off the picture.
- Tool guide xlsx regenerated (`scripts\tool_guide.py`), README tool list, CHANGELOG.

## Tests
- Unit (no Solid Edge, `tests/unit/test_trace.py`): synthetic pages drawn with pillow - an ellipse and a concave
  blob with known size; tangent thin extension lines, coloured dimension lines, a coloured line crossing the
  outline (gap), interior dashed lines, a split line running out of the shape, a rotated shape, two overlapping
  shapes (enclosed + seed), a shape whose end runs dashed behind another next to a decoy dashed circle
  (hidden + through), a tapered rotated shape with `axis`, a raster PDF (pillow saves PDF) -> size / area within
  tolerance, x/y warning when the
  dims disagree, preview mode returns the grid image, clear errors for an open outline / cut region / bad page.
  Scale parser (`1:16`, `3/4"=1'-0"`, `1 1/2"=1'-0"`).
- Guard test stays green (generic wording).
- Real drawings (local only, never committed): the five spike cases re-run through the tool.

## Left to the builder
Internal names, the exact threshold / gap list, tolerances in the unit tests, how the preview grid is drawn,
whether `fit_*` uses Catmull-Rom (spike) or another closed spline.
