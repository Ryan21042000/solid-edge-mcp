# Stability: tip-over calculation from the model

Sources: company work instructions "Check Stability of Pedestal Table" and "Check Stability of Communal and
Conference Tables" (Rev A, 2021); ASTM F2057-23 for clothing storage (see sturdy.md); company Furniture 101
(anti-tip, cantilever). Summaries in our words; the documents themselves stay in `_Training Material`.

## The company method (what the work instruction does by hand)
The work instruction splits the multi-body part into one part per material, applies each material, assembles them
with the test weight and looks at the center of mass in a side view. Here the script does the same math from
`get_mass_properties` (per-body volume + center of mass) - no item numbers, no assembly, nothing saved.

- **Pass rule:** the center of mass (unit + test weight) stays BEHIND the pivot (leveler / leg / caster / base
  edge) on the loaded side -> no tipping concern. In front of the pivot -> the design must change.
- **Table test weight:** 125 lb, 12 in. diameter (BIFMA X5.5 desk / table test), placed 1 in. in from the top
  edge, at the least stable spot anywhere around the perimeter. Table longer than 72 in.: TWO weights, 36 in.
  apart.
- **Materials (lb/ft3, Solid Edge material):** standard panels 45 (M2) - levelers, grommets, pulls ride with the
  panels; stone / quartz 152 (Quartz; for every check - the communal-table WI's 144 is not used, user 2026-12-13); steel 489 (Steel; the communal WI says 488); glass 162 (Glass, general industrial);
  solid wood 39 (Wood, Oak). **Metal must be modeled as tubing, not solid bar**, or the base mass is far too high.
- The company WI naming for its tip assemblies ("KH TIP - <model>") only matters if the user wants the manual
  assembly; the script needs none.

## Running the check
1. `get_mass_properties(document)` -> `bodies` (name, volume_mm3, center_of_mass_mm) and `bbox_mm`.
   - `status` must be up_to_date. If it is `not_computed` / `out_of_date`, ask the user to update physical
     properties in Solid Edge (Inspect > Physical Properties > Update) - the server never recomputes them.
2. Assign a material to every body that is not standard panel (by name: STONE TOP -> stone, BASE TUBE -> steel,
   GLASS -> glass, solid wood legs -> wood). Everything else = panel. Hardware bodies count as panel.
3. Write the input JSON (scratchpad), run `stability_check.py table|csu <file>` from `<skill>\scripts` with the
   Solid Edge MCP Python: `& "$env:LOCALAPPDATA\Programs\Solid Edge MCP\python\python.exe" -I <script> ...`
   (`python` / `py` may not be on the PC). Standard library only.
4. Report the result in the reply (format in SKILL.md). Always "calculated" - never "passes the test".

### Input fields (lengths in model units, "units": "mm" default or "in")
Common: `frame` {"up": "+z", "front": "-y"} (workspace rule: front = -Y), `floor` = model coordinate of the floor
on the up axis (bbox min z - NOT 0: casegoods put Z = 0 under the top), `bodies` (from get_mass_properties, plus
`material`), optional `default_material` (panel), `densities_lb_ft3` overrides.

`table`: `supports` = floor contact points [[x, y], ...] (leveler / glide / caster centers, or the base outline
for a disc / plinth base); `top` = {"circle": [cx, cy, r]} | {"rect": [x0, y0, x1, y1]} | {"outline": [[x, y],
...]}; optional `load_lb` (125), `inset_in` (1), `two_loads` (auto: top > 72 in.), `load_spacing_in` (36).
Result: worst load spot, combined center of mass, margin (in.) inside the support outline.

`csu`: `front_support` / `rear_support` = coordinate on the front axis of the front tip line (front edge of the
front feet / levelers) and of the back edge of the rearmost supports; `height` (overall); `drawers` = list of
{name, bodies [moving bodies: front + box], travel (how far it pulls out: to the outstop, else 2/3 of the
operational sliding length = inside of front to inside of back), inside [W, D, H] (W, D at the bottom, H = to the
next obstruction minus 1/8 in.), bottom_center [x, y, z] closed, front_top [x, y, z] = a point on the TOP edge of
the drawer FRONT face, closed, pull [x, y, z] optional}; `other_storage_ft3` = storage behind doors (counted 50 %).
Doors are not modeled by the script: check door units by hand (door open 90 deg, its mass out front).

## Rules of thumb (company Furniture 101)
- Anti-tip device recommended (and sold as its own line item) when: taller than 36 in., several drawers that can
  be open together, narrow depth, or a design that is easy to tip. For clothing storage in STURDY scope it is
  REQUIRED in the box (and still may not be used to pass the test).
- Cantilevered pieces (wall-hung nightstands, floating shelves): keep the depth small and the height large; the
  supports are calculated and tested - a liability if built wrong.
- Drawers wider than 36 in.: engineering checks the drawer's own stability.
- Refrigerators in minibars: secure them so they can't slide or tip.

## Known limits of the calculation
- Rigid body, hard floor: no leveler flex, no slide sag, no drawer racking. Margins under ~10 % = treat as fail.
- STURDY test 9.2.3: the 60 lb apparatus is modeled as one point at the top edge of the drawer front; the real
  weights hang either side of the front (close to it). Other drawers that block the weights are ignored.
