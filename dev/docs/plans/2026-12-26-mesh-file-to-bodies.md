# Blender file -> smooth, native Solid Edge bodies in one step (idea of the user, 2026-12-26)

Seen: two SolidWorks tools of others. (a) A Blender add-on: chosen mesh edges -> 3D curves -> 66 patches (4 sides = boundary surface, 5 - 6 sides = fill)
-> knit; about one minute; result = an open surface body of half a chair; boundary patches built without tangency (its own message).
(b) A SolidWorks add-in "import OBJ": piece list with sizes and state, few faces / smoother, mirror + knit of a half or quarter, place at the origin.

## What the server has
`open_3d_file` + `recreate_shape`: closed mesh -> few bicubic patches (`se/mesh_grid.py`), sewn to a solid, distances measured. `subd_fit`, `spline_surface`.

## State 2026-12-26
**User decision: importing an .obj file is the workflow.** No direct link to Blender, no import window, no editable cage ("complicated and time wasting").
Points 1, 2, 4 and 5 are built: `import_mesh` (G102). Point 3: soft pieces already come out with the fewest faces; a looser fit only if a real model asks
for it. Point 6 (window in the panel) is dropped. Open: meshes with triangles between the cells.

## Missing (as planned)
1. Reading the .obj itself, so that the quads survive (Solid Edge's import makes triangles): `se/obj_file.py` (pieces, open rims, units, up axis).
2. Half or quarter pieces: mirror, seam welded on the plane; ask when the open side may be meant (a shell open underneath).
3. A choice: fewest faces / smoother / looser fit for upholstery. Report faces and the largest distance.
4. Place at the origin.
5. One tool for it (name to be found, e.g. `import_mesh`): file -> list of pieces (dry run) -> named bodies. Generic wording.
6. A window in the chat panel's add-in: choose the file, tick the pieces, units, options, Go. After the tool works.

A coarse cage from Blender = the Catmull-Clark surface exactly (`cage_math`), and could also become a real subdivision feature with the same points
(editable cage in Solid Edge): try `CreateCage` from own points or a placed grid.

No Blender add-on is needed: a plain .obj export is enough.
