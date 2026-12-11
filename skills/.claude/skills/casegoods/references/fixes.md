# Fixes and edits on an existing casegood model (from SKILL.md workflow step 4)

General edits (move, resize / stretch, extend with replace_face, holes, placing a standard part, removing a piece,
refused edits, studying a finished body) = the **`edit-part` skill**: follow it. This file keeps only the
casegoods-specific edits.

- **Pieces likely to be removed or changed later get their OWN body from the start** (user 2026-12-01), so a
  removal is one delete_body, not a rebuild.
- **Raising a pocket floor** (2026-12-07): don't move_faces it; extrude-add a layer that STARTS INSIDE the body's
  own material (sketch below the floor) up to the new floor.
- **PULLS pasted in** (2026-12-07): check the orientation first (show_bodies only + right / iso capture). Pull to
  spec length = stretch(axis="x", new_size=L, bodies=["DRAWER PULLS"]) (posts keep their size); move it so the
  post ends touch the front face, centered on the front; copy to the other fronts (move_faces copy_name) + union
  into ONE "DRAWER PULLS" body.
- **LEVELERS pasted in** (2026-12-07): move (mm, exact) into a plinth inside corner with the foot on the floor
  (floor = top of stone - overall H), new_max z = case bottom underside, copy to the corners, union.
- **Library drawers** (one merged body each): place them like any standard part (edit-part); to learn their
  construction use edit-part "Studying a finished body".
