# Seating base construction (legs, rails, stretchers, glides)

Plain solid tools, exact geometry. Example numbers are illustrative (inches); the replay of those calls is
`dev/explore/replay_base.py` (reads them from `%LOCALAPPDATA%\\SolidEdgeMCP\\logs\\actions.log`).

## Read the base from the inputs

- Drawing: leg footprint (front / side spacing), seat height SH, overall height, stretcher size
  (Ø0.75 tube), glides ("Heavy Duty Nylon Glides"), leg material ("Solidwood Leg").
- Designer STEP: leg bodies are planar-faced -> read their vertices (`step_nurbs.Model.vertices`) for exact
  profiles; `scripts/step_bodies.py` lists them with boxes.
- Glides add height: if the drawing's overall height must stay true and the STEP legs reach the floor without
  glides, shorten the legs by the glide height (typ. 1/4").

## Splayed legs turned 45 deg (square legs on the diagonal)

- `add_plane(base="right", tilt_deg=-45, tilt_axis="z", hinge=-3", units="in")` -> a vertical plane along the
  chair diagonal through the front-left and back-right legs (both lie on it).
- Sketch each leg's side profile on that plane (`sketch_from_points`, polygon; plane coordinates from the
  returned frame: a = (P - origin) . sketch_x, b = (P - origin) . sketch_y) and extrude SYMMETRIC with the TOTAL
  leg thickness (1.5").
- The X-rail between those legs: profile on the same plane, symmetric 1".
- `mirror_body(plane="right")` makes LEG FR, LEG BL and the other X-rail.
- Half-lap where the two X-rails cross: two square profiles on the top plane at the rail heights, cut 5/8" from
  ONE rail each (`extrude mode="cut", cut_bodies=[that rail]`, directions normal / reverse).

## Tube stretchers

- `sketch_circle` (Ø0.75) on the front plane at the stretcher's front end (offset = -y), extrude reverse by the
  length, seated into the legs at both ends.
- Hollow it with `thin_wall(thickness=1/16", open_faces=["front", "back"])` (metal tube walls: 1/16, 1/8, 3/16,
  1/4, 1/2"). Never call SE's Thinwall with open faces directly (crash, gotchas G24) - the tool uses a safe cut.
- Mirror for the other side.

## Glides

- `revolve` a small half-profile (e.g. tapered Ø0.56 at the floor -> Ø0.67 at the leg, 1/4" high) on the
  front plane at the glide's y (offset = -y), vertical axis through the leg foot; mirror front/back pairs.

## Checks

- check_design: envelope vs drawing; legs-to-shell overlaps of a few tenths are the legs seated into the shell
  underside (expected); X-rails overlap each other at the half-lap only.
- Feet on the floor (glides at Z = 0), seat height, leg footprint vs the drawing dimensions.
