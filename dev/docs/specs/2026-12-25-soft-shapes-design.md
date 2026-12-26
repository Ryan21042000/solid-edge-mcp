# Soft and curved shapes: soft_block, dome_face, pad_face, add_bar, section_body, and the seating skill

User, 2026-12-25: "start developing the seating tool/skill which we have dropped before. this time I want no mistake, do the real
work and get it done smoothly". Branch `seating` (on top of `shape-copy`).

"Normally designers use Blender to draw seating projects then import them to SE to store data. But I want real design work inside of SE
instead of using third party software": a designer who draws in a mesh modeller today must be able to stay in Solid Edge.

## Why the first attempt failed
Lofts through 35-40 traced sections and subdivision cages: slow (17 min, 311 calls), folded or faceted surfaces, flat end caps, and
nothing the designer could change afterwards. The designers' own models of the same pieces are simple: an outline run up to a height,
one crowned face, normal edge rounds.

## Goal
A piece from a drawing in a few calls: exact overall sizes, native bodies that can be edited (move faces, resize rounds), and a look
like the designer's model. Checked against real models of the same drawings: sizes, seat height, volume, silhouette.

Not a goal: fabric, foam, springs, stitching as geometry; hardware in detail (open_3d_file + recreate_shape bring it in).

## Approaches
1. **Block + crowns cut with exact surfaces + native rounds (chosen).** The crown is the shape an evenly padded skin takes over its
   outline (a membrane), solved as one B-spline surface; its highest point stays on the face, so the overall size is exact. Proven live:
   1-4 s per block.
2. One closed skin around the whole block: folds over itself at the corners. Dropped.
3. Replace Face with the crown: applied late, lost all bodies in 2 of 6 trials (G92). Dropped.
4. Subdivision (the old soft_block): shape only near the numbers, 10 s per block, no editable rounds. The subd_* tools stay for organic
   shapes, soft_block gets the new engine under the same name.

## Tools (generic: no trade words in names or descriptions)
| Tool | What it does |
|---|---|
| `soft_block` (new engine) | one named body from a box or an outline with arcs: crowned top / bottom / sides, rounded corners and edges, one edge with its own radius, wedge height, any direction |
| `dome_face` (new) | a crown on a flat, cylindrical or free-form face of a body that exists already |
| `pad_face` (new) | an even layer on a face of another body (free-form too) as its own body: crowned, rounded |
| `add_bar` (new) | round, square or any section along a path: tapered, bent, curved, twisted, closed ring, hollow, ends cut to directions |
| `section_body` (new) | one smooth solid through any number of cross-sections in space |

`edge` (all crowns): how far in from the outline the crown reaches 90 % of its height. 0 = one full crown (loose padding), a small value =
level in the middle and rounded off near the outline (firm padding, tight upholstery).

Numbers only, unit tested: `se/crown.py` = the membrane over an outline, `se/sheet.py` = the surface behind a face with lengths in mm,
`se/padding.py` = the plan of a block (all edges known beforehand), `se/skin.py` = surfaces through sections, `se/spine.py` = paths.
Solid Edge: `se/dome.py`, `se/pads.py`, `se/bars.py`.

## Rules
- A crown that would cut off something else, crowns that meet without an edge, radii that don't fit: refused with the reason and the
  limit, before anything is modeled. A step Solid Edge refuses: the unfinished body goes, the answer says which step.
- The answer gives the real box, so that a drawing's size can be compared at once.

## Seating skill
In the KH workspace (own branch): how to read a seating drawing, the parts of a seat and how each is modeled with the tools above, what
to check (overall sizes, seat height to the crown, seat depth, back angle), typical sizes when the drawing has none.
Proof: pieces from the practice drawings built only with the skill, compared with the designers' models.
