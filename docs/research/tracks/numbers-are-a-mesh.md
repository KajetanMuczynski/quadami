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
