# Track numbers-are-a-mesh: plan file

Brief: `docs/research/briefs/numbers-are-a-mesh.md`. Branch `exp/numbers-are-a-mesh`. Lane P for points 1 to 3
(results unconfirmed until the coordinator runs the whole sets). Findings of points 1 to 3:
`docs/sessions/2026-12-08-numbers-are-a-mesh-points-1-3.md`.

## numbers-are-a-mesh-1: what "the complex is a mesh" means (definition, written 2026-12-08, before any design)
The quad complex of the whole numbers is built as a combinatorial map by `tools/bench/numbers_mesh.py`: unit
squares of every cell, twins across each unit of a T-mesh edge, zero cells laying their two long sides onto each
other, vertices as corner orbits. It **is a mesh** when all of these hold:
- (a) the map is sound: every unit on one or two quad sides, glued opposite ways round (orientable); no T-mesh
  node split over two vertices and no nodes joined by zero edges in two vertices (pinch); V - E + F equal to the input's Euler number;
- (b) its edge graph is simple: no edge from a point to itself (closed grid path of length 1) and no two
  different edges between the same two points (closed grid path of length 2);
- (c) every connected component has more than two quads. This rules out the pillow (two quads on all four
  sides) and the one-quad sphere (R, P, R, Q), which passes (a) and (b) but has a corner twice. The fresh review
  found that hole (`exp/review-mesh-condition` 58e873dd). The definition was amended on 2026-12-08, before
  any design or code of point 5.
Under (a), (b) implies four different corners on every quad and no two quads on the same four corners when
the component has more than two quads (argument in the session note, [I]; checked on the cases there, [M]).
Prior art (found by the review, checked by me in the PDF text, section 2): Eppstein, Goodrich, Kim, Tamstorf
2008 define a quadrilateral mesh with "(V, E) forms a simple connected undirected graph". They also require that
"any two quadrilaterals share a single edge, share a single vertex, or do not share any features", which forbids
valence-2 vertices. So (b) is known, not new. Which of the two definitions point 4 aims at is Kajetan's choice.
Vertices of valence 2 (two quads sharing two consecutive edges) are allowed by (a) to (c): OBJ, OpenMesh and Blender hold them,
and the field's two-quarter cones already make them on 16 vertices of the closed fixtures.

This definition is the test the lines of point 5 will use. It is not changed after results.

## Design (point 4): not started
Waiting for the report on points 1 to 3. Rules and lines go here, numbered numbers-are-a-mesh-2 and on, before
any code of point 5.

### Amendment after the decision (2026-12-08, Kajetan's choice on the card)
The target is numbers-are-a-mesh-1 as amended: a simple edge graph, with valence 2 allowed. Eppstein 2008's stricter
mesh (no valence 2) is not the target. Valence-2 vertices come from the field's two-quarter cones, not from the numbers.

## numbers-are-a-mesh-2: the repair (design, written 2026-12-08, before any code of point 5)
Where: a step after the quantizer's stage II, on its final numbers. It is not a constraint inside stage II. Reasons:
(1) A step that only acts when a short cycle exists leaves every solve that is already a mesh exactly as it is.
That is Kajetan's condition ("if it causes real meshes to become unusable, skip it"). A refusal inside stage II
would change the greedy path of every solve that passes through a short cycle on the way. (2) Stage I's output
can already hold short cycles, and stage II refusals cannot remove those. A constraint version can come later,
measured against this one.

Rule, in order:
- R1 (find): build the map (`numbers_mesh.build`). List its short cycles: every edge from a point to itself, and
  every pair of points joined by more than one edge. If there are none, stop: the numbers are not touched.
- R2 (choose an edge to lengthen): take the first short cycle in a fixed order (smallest vertex id, then the
  smallest T-mesh edge id among its units). For each unit of the cycle, in that order: if it lies on a T-mesh edge
  e, the candidate is e; if it lies inside a cell, the candidate is the first edge (in the cell's side order) of
  the cell side parallel to it. Taking that edge's strip widens the cell across the unit.
- R3 (least change, greedy): for the candidates in order, take the quantizer's own cheapest adding strip
  (`usable_strip(e, adding=True)` of `review/2026-12-02-part-c/port_quantizer.py`, the Python transcription of
  stage II's search, with the quantizer's own weights). Apply the first one that exists. If no candidate has a
  strip, the repair fails on that solve and says so.
- R4 (repeat): back to R1. Cap: 3 strips per short cycle found in the first R1. Reaching the cap is a failure.
- No number ever goes down, and nothing outside R3's strips changes.
Why this should end and should not break validity: the argument is kept private (Kajetan's rule of 2026-12-08;
`private/discoveries/`). It is [I] until the lines below are measured.

Lines (fixed now; set: the 12 fixtures for development, then `closed`, `primitives` and the blade once by the
coordinator; no line, set or arm changes after results):
- NM2-L1 (mesh): after the repair, `numbers_mesh.py` reports a mesh on every solve. The four counts are 0, every
  check of (a) passes, and every component has more than 2 quads. The probe (`review/2026-12-08-slice/complex.py`)
  agrees.
- NM2-L2 (consistent): on every cell, the opposite sides sum to the same number. This is checked from the edge
  numbers directly, not through the map.
- NM2-L3 (untouched): on every solve that was already a mesh, the numbers are identical to the quantizer's.
  On the others, no number went down.
- NM2-L4 (quads): the change in quad count equals the sum over the applied strips of what each strip adds,
  computed from the cell sizes before and after that strip. The map's quad count equals sum over cells of w h.
- NM2-L5 (still valid): the transcribed `valid()` (Campen's separation with M1) holds after the repair on every
  solve where it held before, and the S1 and S2 counts of `numbers_mesh.py` do not grow.
- NM2-L6 (extractor, coordinator's sets): the slice with the repaired numbers gives a quad mesh with exactly the
  repaired quad count on every solve where steps Z and T still pass. Reported, not a line: Z and T results,
  folded quads and the energy change.
Fails as a method if L1, L2, L3 or L5 fail on any solve of the sets, or if L6 fails on any of the 10 `closed`
solves. At most two named fix rounds, for code defects only.
