# 2026-12-08 · step-o worker (cloud) · step O version 1 on the twelve fixtures
- Repos/commits: branch `exp/step-o` from `exp/guide-ring-cycles` `da45b7b4`; plan `9245666` (before code); code in
  the commit that adds this note.
- Did: wrote the plan (`docs/research/tracks/step-o.md`); counted the cells' size ratios (`tmesh_cellscale.py`);
  Kajetan chose one scale per cell (written into the plan before code); built `tmesh_optimise.py` (projected Newton
  per cell, bounded step, exact sign where small) and `tmesh_slice.py --optimise newton`. Fast gate GREEN after the
  change (38 members, 0 differ). Two runs give the same rows (energy and counts; seconds left out).
- Measured [M], fixtures only (development, not the test; the three sets are the coordinator's):

| | `primitives` (6 solves) none | newton | `closed` (6 solves) none | newton |
|---|---|---|---|---|
| O1 holds (no triangle area <= 0, no cell's energy up) | | 6 of 6 | | 6 of 6 |
| O2 holds (border places bit-identical) | | 6 of 6 | | 6 of 6 |
| S1t holds | 6 of 6 | 6 of 6 | 6 of 6 | 6 of 6 |
| X1 holds | 6 of 6 | 6 of 6 | 5 of 6 | 5 of 6 (same solve, the extractor aborts) |
| X2 folded quads | 6 on 3 solves | 7 on 2 solves | 30 on 4 solves | 30 on 4 solves |
| energy D per triangle, highest | 1.56e8 | 1.14e3 | 3.89e9 | 7.65e6 |
| energy D, median of the solves' medians | 5.10 | 4.48 | 9.24 | 5.83 |
| time of O (CPU) | | 3.3 s | | 4.6 s |

  Cells stopped: primitives 61 by two short rounds, 2 by no step kept (the cube, already at D = 4); closed 220 by two
  short rounds, 53 with nothing to move, 1 by no step kept. No triangle was out of the energy (P6).
- Found: by the plan's own falsifier ("if X2 does not fall on the fixtures' `closed` and `primitives` solves ... version 1
  is reported as failed"), **version 1 fails on the fixtures**: the energy falls by orders of magnitude, X2 does not
  (36 to 37). On `ellipsoid_0.15_0.003/quality-t150/u1#60` the output's vertices move by up to 1.42 (model about 2
  long), yet the same 11 face indices are folded before and after [M]. So on that solve the folds do not depend on the
  inner places of the cells [I]. Not named as a cause: 5 of the 11 straddle the sheet (thickness 0.0057, median quad
  edge 0.098), 6 do not; whether the rest sit at nodes or wall vertices (fixed in version 1) was not measured.
- Next: the coordinator's call whether the three sets are still run once (lane R says so; the fixtures are 36 folds,
  the blade's 266 are the target). A measure of which folded quads touch a fixed place (node or wall vertex) would
  tell whether version 2 (sliding walls) can reach them.

What would falsify this: the whole sets or the blade showing X2 falling clearly with O; a bug by which the optimised
places do not reach the extractor (checked against: the output's vertices differ by up to 1.42 between the arms).
What I did not re-check: the 4 x 4 Hessian against finite differences (only the gradient, on a toy cell: directional
derivative -2.2085 analytic route against -2.2085 numeric); X2's code (`metrics.folded_faces`, shared); the blade.

## Addition: where the folded quads sit (coordinator's request, same day)
Script `tools/bench/tmesh_foldplace.py` (read-only): each output corner is matched by its 3D place to a whole-number
point of a cell's map (0 corners unmatched on the 11 solves with a quad mesh) and labelled node (a T-mesh node of that
cell, from `reading`), wall (elsewhere on the cell's border) or inside; a quad takes its most fixed corner's label.
Measured [M], fixtures, one route only:

| quad's most fixed corner | folded, no O | folded, O | all quads |
|---|---|---|---|
| node | 34 | 34 | 873 (12 %) |
| wall | 2 | 2 | 2,396 (33 %) |
| inside | 0 | 1 | 3,977 (55 %) |

The 11 folded quads of `ellipsoid_0.15_0.003/quality-t150/u1#60`: 10 have a corner at a node, 1 on a wall, none only
inside [M]. The one fold O added (`prim_cone`) is an inside quad. Inferred [I], not checked by a second route: the
folds of the fixtures sit at nodes, which version 1 and the planned version 2 both keep fixed, so neither can reach
34 of the 36; sliding walls (version 2) could reach at most 2. Not separated: nodes at cones against T-junctions.

## Addition: which step makes each fold (rule in `docs/research/tracks/step-o.md`, written before the run)
Script `tools/bench/tmesh_foldcause.py`, fixtures, arms `none` and `newton` [M]. The two fold tests (`metrics` and
our own) agree on every quad of both arms. Quads matched across arms by cell and whole-number corners; 28 did not
match, all on `prim_cylinder_open` (one cell that meets itself, a corner has two names in it), a solve with no fold.

| | `primitives` | `closed` | all |
|---|---|---|---|
| folded without O | 6 | 30 | 36 |
| of them still folded with O (not made by O) | 5 | 30 | 35 |
| removed by O | 1 (wall) | 0 | 1 |
| made by O | 2 (1 inside, 1 wall; both on `prim_cone`) | 0 | 2 |
| folded with O | 7 | 30 | 37 |
| without O, rule a: a map triangle under the quad not positive (T) | 0 | 0 | 0 |
| without O, rule b: surface under the quad turns past 90 degrees | 0 | 14 | 14 |
| without O, rule c: placement | 6 | 16 | 22 |
| without O, a corner at a node | 5 | 29 | 34 |

`primitives` 6 -> 7 is O making 2 folds on `prim_cone` and removing 1 on `prim_cone_open` [M]; both quads it folded
exist, unfolded, without O. The 36 folds without O exist before O runs, so they are not from O [M: O switched off].
What would falsify this: a different quad identity (e.g. by 3D centroid) giving other pairs; the surface test (rule b)
uses bounding-box overlap, so it may count a triangle just beside the square.

## Addition: what removes the 36, by node kind (coordinator's request, same day)
Script `tools/bench/tmesh_foldoptions.py`, fixtures, without O, against the guarded relaxation of branch
`exp/quad-relax-guard` at `e4ff8ea4` (`tmesh_relax.py run ... --keep`, run from a worktree of that branch; its faces
equal the slice's on every solve) [M]. Node kinds from step Z's records: cone (critical, no marked line), line corner
(critical, on a marked line), line node (not critical, on a marked line), T-junction (other).

| cause (rule a-c) | folded without O | unfolded by the guarded relaxation | still folded |
|---|---|---|---|
| surface | 14 | 11 | 3 |
| placement | 22 | 21 | 1 |
| all | 36 | 32 | 4 |

The relaxation folds no new quad on the fixtures. The 4 left all touch a node on a marked line or a cone: quads with
cone+line corner (1, placement), T-junction+cone (2, surface), line corner+line node (1, surface).
Node vertices that are quad corners, moved by the relaxation / kept: cones 67 / 6, T-junctions 123 / 3, line corners
0 / 67, line nodes 0 / 83 (it holds everything on a marked line). 166 T-junction and 44 line-node vertices of step Z
are not quad corners (not looked into).

**Correction** to the addition above: rule b ("the surface under the quad turns past 90 degrees") holds for the
corners where they are; I wrote that no map can fix such a fold. Wrong: 11 of the 14 are unfolded by moving the
corners elsewhere on the surface [M]. Rule b does not show that a smaller size is needed.
Caveat: the relaxation's own line 2 (marked lines held, checked by a second route) does not hold yet (its commit
`e4ff8ea4`: "line 2 defective, 2b fails on closed"), so "keeps marked lines" is not yet checked there.

## Addition: what blocks the 4 folds the relaxation leaves (rule in the track file, written before the run)
Script `tools/bench/tmesh_foldblock.py`, relaxation imported from a checkout of `exp/quad-relax-guard` `e4ff8ea4` [M].
All 4 are on the `ellipsoid_0.15_0.003` solves (a sheet 0.0057 thick under quads about 0.1 wide).

| quad | node kinds at its corners | held corners | P1 1000 sweeps | P2 held corners freed (breaks lines) | P4 split 2 x 2 | reading |
|---|---|---|---|---|---|---|
| u1#60 quad 131 | line corner, line node | 3 | folded (178 sweeps) | unfolded | folded | held by the marked line; whether sliding the line node is enough was not tested |
| u1#60 quad 163 | cone, line corner | 1 | folded | unfolded | folded | needs the held corner to move [I: it is the line corner, which may not move] |
| t150/u2#59 quad 234 | T-junction, cone | 0 | folded (297) | folded | folded | no probe unfolds it; touches a cone (association only) |
| t500/u2#58 quad 546 | T-junction, cone | 0 | folded (667) | folded | unfolded | a smaller size here unfolds it (emulated) |

The sweep cap blocks none of them. Freeing the held corners folded no other quad. P3 ("cone at a corner") is a label,
not a probe: it does not show that the cone is the cause.
