# Track acute-filter: keep hard edges that the acute-sector filter drops

Branch `exp/acute-filter`, cut from `exp/guide-ring-cycles` at `bcce921d`. Worker thread, lane R (a rule with
lines, fixtures first; the coordinator runs the whole sets and the blade). Written 2026-12-08, before any code
of the arm and before any result of it.

## 0. What the filter is (read from the code, `src/AutoRemesher/quadparameterizer.cpp`)
- `acuteSectorCorners`: walking face by face round a vertex from one hard edge to the next, a sector whose
  angle sum is under 45 deg is acute. Every hard edge with both ends within `quadEdge / sin(max(angle, 30 deg))`
  of such an apex loses its isoline constraint (keeps its field lock). Recorded as `acute_rel_edge` in the
  `crease_constraints` record (`guide_constraints` for marked lines alone).
- Why (the code's comment, TODO 2.5): the field meets both edges of an acute sector with the same isoline family
  (the sector's quarter-turn count, round(2 angle / pi), is 0; a quad corner needs 1), so isolines on both pinch
  the sector to a point and fold the map. [I] The reach is then not a margin: two lines of one family at angle
  `a` are one quad apart only at distance `quadEdge / sin a` from the apex, so with a count of 0 no rule can keep
  both lines closer to the apex than that. Keeping them needs a count of 1: the apex becomes a quad corner.
- Known before this track: `--experiment guide_acute=keep` (2026-11-26) keeps marked edges and still drops the
  others; the release-wedges switches. Neither sets the count to 1.
- Papers: keyword search (`pdftotext`, terms acute, sector, corner, multiple of) in Bommes 2013, Campen 2015,
  Lyon 2019, Lyon 2021, Myles 2014, Pietroni 2021 (project files). None states a rule for a feature sector that
  rounds to 0 quarter turns. Pietroni 2021 fig. 19 keeps features "even when this necessarily implies ...
  extremely acute angles" (patch layout, not a field rule). Lyon 2019 sec. 4 assumes parametric corner angles
  pi/2 or pi. A minimum of one quarter turn per feature sector is, as far as the held papers show, not stated;
  it is the plain reading of "a quad corner needs 1" and is not claimed as ours.

## 1. Rule acute-filter-1 (arm Q, `--experiment acute_filter=quarter`)
For each acute sector (the product's own test above) with angle at least 15 deg:
1. The sector's faces round the apex, from the face across the first hard edge to the face at the second, and
   the inner edges between them (as `followGuides` walks a guide vertex).
2. The quarter-turn count of the sector = axis of the second edge in its face's frame minus axis of the first
   edge in its face's frame minus the sum of the inner edges' rotations (mod 4). Target: the count that a sector
   of 90 deg gets in the same walking sense (one quarter turn).
3. If the count is not the target, re-round one inner edge by the difference (+1 or -1): the one whose field
   residual is closest to rounding that way, among inner edges not already re-rounded whose far end lies on no
   hard edge. The apex's cone angle changes by one quarter and the far end's by the opposite (the cone moves
   one edge off the apex, as `raiseSmallConeAngles` and `followGuides` already do). The re-rounded inner edge
   is marked re-rounded (it is no hard edge, so no constraint is lost).
4. Sectors so fixed no longer make apexes for the reach test; the reach test runs as now on the apexes of the
   sectors left (under 15 deg, no inner edge, or no allowed edge), so their edges are dropped as today.
5. The sectors and their outcome go into a new record `acute_sectors` (sectors, fixed, under 15 deg, no inner
   edge, no allowed edge). `crease_constraints` keeps its fields and meaning.
Switch unset: output byte-identical to `bcce921d` (checked on the fixtures' re-made inputs and on the
ci/output_gate meshes before results).

## 2. Control arm K (`--experiment acute_filter=off`)
No acute test at all: every hard edge keeps its constraint, the counts stay as rounded. Report only. It is the
second route for the filter's named cause (folds or failures where acute edges are kept with a count of 0) and
for the size of the loss (constrained length K minus A0 against `acute_rel_edge` of A0).

## 3. Sets and measures
Development and test of this track: the 12 fixtures of `tools/bench/gate/fixtures`, inputs re-made as the
review did (`make_synthetic.py`, `make_primitives.py`, `ab.perturbed`), the CLI run with the four research flags
of the README, traced records checked against the fixtures (same `tgeom`) for A0. Arms A0 (switch unset), Q, K.
One replicate each, as the fixtures are: every result is **unconfirmed** until the coordinator's whole sets.
Measured per solve, all from repo scripts: `crease_constraints` shares; `acute_sectors`; cones (traced record);
`tmesh_runs.py` (Z, T lines); `tmesh_slice.py` (X: quads equal to the quantizer's count, folded quads);
`numbers_mesh.py` (from `exp/numbers-are-a-mesh`, read-only); `lines_followed.py` (held-line ends off the grid).

## 4. Lines (fixed now; never changed after results)
- acute-filter-L1 (purpose): over the fixture solves whose A0 `acute_rel_edge` is above 0, Q's summed
  `acute_rel_edge` is at most half of A0's.
- acute-filter-L2 (no harm, pipeline): over the 12 fixtures, Q has no solve failing that passes in A0 in any of:
  CLI exit and traced record present; T1, T2; Z not stuck; extractor quad count equal to the quantizer's;
  `numbers_mesh.py` reports a mesh.
- acute-filter-L3 (folds): slice folded quads summed over the 12 fixtures, Q at most A0 x 1.10 + 5.
- Verdict: Q passes if L1, L2 and L3 all pass; otherwise it is reported as failed. At most two fix rounds, for
  code defects only (a wrong walk, a wrong sign), never a change of the 15 deg floor, the target or a line.
- Report only: cones, quads, held-line ends off the grid, K's numbers.

## 5. Not in this track
The blade (needs its input mesh; the coordinator runs it), the whole sets, replicates, step O, `tmesh_zero.py`.
