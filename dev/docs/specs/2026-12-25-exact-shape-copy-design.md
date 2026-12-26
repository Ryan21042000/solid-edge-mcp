# Exact shape copies: open_3d_file, recreate_shape

User, 2026-12-25: "I like the way 3D Build artifact can model the exact shape of a 3D file ... imitate the ability ... apply it
on this server." Branch `shape-copy`, merged only after the user's OK.

## Goal
Take a 3D file or any body and model its exact shape as native, editable Solid Edge geometry, free-form surfaces included, with a
check that proves the copy matches. What is too sculpted to rebuild is copied exactly and reported as such.

Not a goal: meshes (no exact faces), sketch-by-sketch history of the original author, saving or changing the source file.

## Approaches
1. **Read the faces, find the features, rebuild with the server's own tools, compare (chosen).** Exact numbers, editable result,
   every claim checked. Work: the reader.
2. Solid Edge's own feature recognition / Heal and Optimize: tried on real files, turned no free-form face into a plane or a
   cylinder and made no features. Dropped.
3. Only the exact body copy: always works, but gives one plain body. Kept as the fallback.

## Parts
| Module | Job |
|---|---|
| `se/import3d.py` | a copy of the file in scratch, `Documents.OpenWithTemplate`; mesh bodies are marked |
| `se/shape_read.py` | faces, edges, loops, B-splines, curvature as plain numbers (COM); the read_shape answer |
| `se/shape_geom.py` | layers along an axis, turned profiles, tapers, holes, edge rounds, chamfers |
| `se/shape_cuts.py` | a straight stock with cuts: trims, outlines, balls / rings, free-form skins |
| `se/shape_pipe.py` | bent rods, wires, tubes, rings |
| `se/shape_lathe.py` | pieces turned all over, with cuts across a leaning end |
| `se/shape_features.py` | loose pieces, hollows, cutouts / pads from any side, the simplest complete reading, build steps |
| `se/shape_curve.py`, `se/nurbs.py` | B-spline curves and surfaces: nearest point, trim, exact extension |
| `se/spline_surface.py` | an exact B-spline surface in a part |
| `se/shape_copy.py`, `tools/shape3d.py` | the order of work: read, rounds off, build, rounds on, compare, fall back |
| `se/shape_compare.py` | surface by surface, edge by edge, measured distance; free-form faces at many points (two per knot span) |

Everything except `import3d`, `shape_read.extract`, `spline_surface` and `shape_copy` is pure geometry and unit tested without
Solid Edge.

## Rules
- A reading counts only when every face is explained and the volume agrees; the comparison afterwards is the proof (0.01 mm).
- Rounds that no outline explains: Solid Edge's own Delete Rounds on a helper copy, read the sharp body, put the rounds back with
  their radius on the same edges.
- The exact copy = a new body with a 1 mm block, then `Model.ReplaceBodyByTag` (G89), used only inside recreate_shape. A general
  part-copy tool stays on the dropped list (G51).
- A body like one already done takes the same way at once (same volume, same faces).
- Helper bodies, planes and surfaces are deleted at the end; the finished body doesn't need them (checked: compared again after).
- One body goes wrong -> its reason is reported and the next one gets its turn. One call stops after about 3 minutes and lists the rest.
- The source part is never changed; the target follows the normal write rules.

## Checked
Six practice parts, then twelve blind ones (made by another agent, not looked at before the first run): first run 8 of 12 rebuilt,
after the fixes 17 of 18 rebuilt and identical within 0.007 mm; the bracket with blended ribs is copied exactly.
Then 37 real files (furniture, 1 to 60 bodies each): 2 refused by Solid Edge, 3 cut off by its crash (G39), all bodies of the others
either rebuilt or copied exactly. Sculpted pieces, castings and threads are the ones that are copied.
An independent review found 12 mistakes; all fixed, with tests.
OFFLINE only so far. Teamcenter on: untried.
