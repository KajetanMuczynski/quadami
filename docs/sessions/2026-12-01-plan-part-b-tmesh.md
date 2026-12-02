# 2026-12-01 · Claude (cloud thread) · PLAN: part B, the T-mesh (motorcycle graph) of the map before rounding
- Written and committed before any code for it. Source: Quantized Global Parametrization (2015), sections 5.1, 5.3,
  9.1, 9.2 and appendix A, read from the PDF (`2026-12-01-qgp-read-and-noise.md`).
- Asked (Kajetan): develop part B without running in circles; ratcheting is strictly forbidden.

## Checked before planning (existing dumps, no new run) [M]
- The blade is a CLOSED mesh: 0 border edges at 692 and 2,770. I wrote twice today that it is open; that was wrong.
- On the three models the open borders are held on a map line along 98 to 100 % of their length (whole border held
  in 83 of 102, 89 of 99, 22 of 25 and 12 of 14 island solves; lowest island 64 %). So the paper's treatment of
  borders as marked lines applies almost everywhere; the stretches not held are the case the paper leaves open and
  are counted, not hidden (below).

## What is built (measurement only: the run's output must not change)
`--experiment tmesh=1`, per island, on the map before rounding:
1. Contract: no bad face, every cone wound as the field asks. An island that does not meet it is not traced and is
   counted as "contract not met".
2. Marked lines and borders that are held on a map line become edges first; a held line with no cone on it gets a
   start point at each end. An island with no cone and no held line gets one start point.
3. From every start point, one path per map direction it has (a valence-k cone: k), following the map's isolines
   through the triangles and across seams, all advancing together by map distance; a path ends where it meets an
   existing edge or path (a T-junction), a cone, or another start point.
4. Cells are assembled; each T-mesh edge gets its length in the continuous map (the ideal length of part C).
Records per island: nodes, edges, cells, T-junctions, the checks below, time.

## Lines, fixed now
- B1 Every cell has exactly four corners in the map (any number of T-junctions on its sides).
- B2 Nodes - edges + cells equals the island's Euler characteristic.
- B3 In every cell the two pairs of opposite sides have equal summed lengths in the continuous map, to within
  1e-6 of the cell's longest side (the paper's equation 4 holds exactly for the continuous map).
- B4 Every held marked or border edge lies on a T-mesh edge.
- B5 Outputs byte-identical to the same arm without the switch.
- Reported with no line: edges per start point (the paper says the size is linear), islands with the contract not
  met, border length not held, time.

## Sets and arms
- Blade, plain + 5 replicates, fold fallback off, with the part A substitutes that gave 21 of 24 clean maps
  (`cover_lattice=cones`, `continuous_stiffen=10`, `split_bend_faces=1`, `untangle_patience=60`,
  `untangle_iterations=300`) plus `continuous_retarget=1` so the traced map is the repaired one.
- `closed` and `primitives`, default settings plus `continuous_retarget=1`, plain + 5 replicates.
- The three models are NOT in the pass line (their maps mostly do not meet the contract); they are run once at the
  end and reported.

## Verdict
- PASS: B1 to B5 hold for every island that meets the contract, in every run of the three sets.
- FAIL: any island that meets the contract and breaks B1, B2, B3 or B4, or any output that changes.
- No middle verdict.

## Rules against ratcheting, for this part
1. The lines above are not changed after a result is seen. If a line proves ill-posed, that is written down as a
   plan error, the affected runs are void, and a corrected line needs a dated addendum with the reason before any
   new run.
2. A failing line is first checked for a bug, meaning code that does not do what the paper says. At most two
   fix-and-rerun rounds per failing line. A third failure is reported as a wall, with the failing islands listed.
3. No new switch, variant or tolerance is introduced to make a line pass. No mesh is dropped from a set. Islands
   not traced are counted in every table.
4. Every run is reported once, with its verdict, including the failed ones.
5. If more than a quarter of the blade's runs do not meet the contract, part B cannot be judged on the blade; that
   is reported as such and not worked around.

## What part B does not show
That quantization helps. It only makes the structure parts C and D need.

## Addendum, 2026-12-01 (night), after reading four more papers; written before any code or run
Source: `2026-12-01-four-papers-read.md`. Lines B1-B5, the sets, the verdict and the rules are unchanged.
What changes is the construction, where the plan had gaps:
1. Start points. A closed held loop (marked line or border) with no cone and no crossing on it gets one start
   point, at its vertex with the lowest index, with four directions (two along the loop, two across). Reason:
   the plan gave held lines a start point "at each end" and a loop has none; by Eppstein 2008 (lemma 2) a region
   without irregular vertex may be an annulus, which has no corners and would break B1 and B2 by construction.
2. Arrivals at the same map distance: head-on, both stop; three or four at one point, all stop; two at a right
   angle, the handedness rule of Eppstein 2008 section 5. Same-speed advance stays as planned.
3. The contract's "no bad face" is the exact orientation test on a cleaned COPY of the map (QEx 2013 section 3:
   rotations rounded, a cone on the fixed point of its transition, coordinates and shifts cut to one binary
   grid). Orientation zero counts as bad. The copy is used for tracing only, so B5 is untouched. Cutting shifts
   that are not whole numbers is my extension, not in the paper.
4. Records, no line: per path its edges in order and what stopped it (part C needs this for Lyon's lemma). The
   existing report "edges per start point" is read against Eppstein's bound of 8n - 8X edges, which holds for
   islands with no held line only.
5. Known before the first run, so that it cannot be discovered later as an excuse:
   - no paper read proves that a seeded region without cones ends as disks; B1 and B2 are the test;
   - no paper read specifies how one path is tested against another; that part is our own design;
   - border stretches not held on a map line stay counted and unexempted, as planned.
Collision with earlier tests: none. This adds no line, no tolerance and no switch.

## Addendum 2, 2026-12-02, written before the code change and before any run of it
Source: section 9.1 of Campen et al. 2015, re-read with the page Kajetan sent; his decision: "I would match
it, since its confimed to work".
- What the built tracer does: every end, corner and crossing of held lines is a start point with a path in
  every free direction (recorded as a departure from the plan in `2026-12-01-results-part-b-tmesh.md`).
- What the paper does: paths first run along the marked lines. A line with a cone on it gets no added start
  point: the path from the cone runs along the line and goes straight on past its end. Only a line with no
  cone gets added (valence 4) start points, at its ends.
- Change: the end of a held line (an inner vertex that is no cone, with exactly one held edge on a map line and
  no other held or border edge) sends out ONLY the straight continuation of the line when, walking back along
  the line in a straight course through its vertices and through crossings, a cone is reached. Otherwise it
  stays a start point with all three free directions, as the paper's added start point. Cones, corners,
  crossings, lines ending on a border and closed rings (addendum 1) are untouched: at a corner or crossing the
  paper's rule and ours give the same paths.
- Why it matters: the two side paths at such an end are edges the paper does not have; in part C each would
  become an extra constraint.
- Test: lines B1-B5, sets, replicates and rules exactly as before; the three models once, reported. The first
  run of each set is the one reported. Expected and stated now: the number of paths is lower or equal on
  every solve; nothing else is predicted. A set that passed and now fails is reported as a failure of this
  change, and the earlier result stands for the earlier construction only.
- B5 is taken against the existing runs without the switch (blade `75d92cf6c577+ba08ba91`, public sets
  `b96f8b1f10ad+c034ba92`): a different build of the same solver code, so identical outputs show more, not less.
- Collision with earlier tests: the results of 1 December describe the earlier construction and are not
  re-labelled; the review by the fresh worker covered that construction, not this one.
