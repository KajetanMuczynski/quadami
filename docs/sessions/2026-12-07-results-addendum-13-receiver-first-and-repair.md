# 2026-12-07: results of addendum 13 (receiver first in step Z, Shen's repair in step T), and what the papers say

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan, 13:37): "Do it, those are the only ways. Also,
are you certain that no paper solves our issues? Prove it, re-read the papers we have". Plan: addenda 13
(`7ad16abf`, before any code) and 13a (corrections during development, before any test run) in
`2026-12-02-plan-part-d-realization.md`. Code frozen for the test at `023f87bf`; the test was run once and no
fix round was used. Labels: [M] measured, [C] checked by a second route, [I] inferred.

## State (commit `023f87bf`, every solve, split arm) [M]
| Line | Blade (20) | `primitives` (204) | `closed` (422) |
|---|---|---|---|
| Stuck | 0 | 0 | 0 (was 1) |
| Z1 (marked walls kept, cells sound) | 20 | 204 | 421 (was 420) |
| Z2 (reading equals the layout) | 20 | 204 | 422 (was 421 of 421) |
| Z4 (no wall of length zero left that is not held) | 19 | 204 | 422 |
| T1 (no map triangle of area zero or less) | 20 | 204 | 422 |
| T1s (floor, the line) | 20 | 204 | 422 (was 419 of 421) |
| T1f (floor, our reference, reported) | 20 | 204 | 422 |
| Highest energy, T1f (what the runner's summary prints) | 5.8e11 | 4.7e10 | 5.0e18 |
| Highest energy, T1s | not printed | not printed | 2.4e19, in a repaired cell [C] |

- Line G holds: no solve of the 646 that held Z1, Z2, T1, T1s or T1f at `fac87186` fails it now. Changed solves:
  the stuck one (now Z1, Z2, T1, T1s hold) and the two floor failures (now pass). [M]
- The blade under the whole gate (16 members, split, snap and mix10 arms, controls): every member the same as
  after round 1, the manifest identical byte for byte. [M]
- Left: Z1 on `closed` `ellipsoid_0.15_0.003/quality-t150/u2` (a held wall removed on the side that is not
  kept, rule R5: the decision of 6 Dec to keep) and Z4 on the blade's `quality-t692/u5` (4 walls). Neither is
  touched by this addendum.

## What was done
- V1 (ours). Before a zero strip is handled, a zero strip lying across both of its sides is handled first. On
  all 646 solves it fires once, on the stuck solve. [M] It is not a rule that makes step Z end whatever the
  order of the strips: see the reviewer's result below.
- W (Shen 2019). `tools/bench/tmesh_repair.py`: when a cell's Tutte map has a triangle that fails T1s, the
  failing region is collapsed (algorithm 1) and the vertices are put back one by one with a line search and
  smoothing (algorithm 2). At the line's limit it runs on 2 cells of 26,893 (the two failures): 24 failing
  triangles, 14 vertices collapsed and put back, both repaired. [M]
- The self-test (nested triangles, Tutte's map exponentially small) is a member of the fast gate: 103 and 283
  triangles above 1e20 before, 0 after. Also run by hand: 120 and 300 levels, repaired. [M]

## What I had wrong, found before the test
Addendum 13's W2 and W3 were my reading of the paper from yesterday's notes, and they departed from it in three
places. The self-test showed each departure breaks the method (no nested cell of 30 levels or more repaired):
1. I tested the triangles a collapse makes; the paper does not, and inside a failing region none can pass.
2. I always moved the vertex put back; the paper moves the one whose fan is under a half turn (figure 5).
3. I smoothed toward the mean of the ring, which is Tutte's own direction; the paper minimises the symmetric
   Dirichlet energy.
Corrected in addendum 13a. One whole-set command was started by mistake while wiring switches (43 solves of
`closed`); stopped, output deleted unread.

## A limit the paper does not have [M]
A triangle with two border vertices cannot have an energy below s^2 + 1/s^2 + 2 (s: its border edge over the
reference edge), wherever its third corner is. The paper's meshes have no such limit in practice because its
border is one polygon chosen freely; ours is placed by step Z. At 1e20 no cell is in this case. In the stress
arm it is the only reason a cell is not repaired (next section). The cure for those is in the border places
(R7) or step Z, not in W.

## Stress arm, declared in addendum 13: the limit at 1e10 [M]
| | Blade | `primitives` | `closed` |
|---|---|---|---|
| Cells with a triangle above 1e10 after Tutte's map | 2 | 21 | 16 |
| Repaired | 0 | 7 | 5 |
| Not repaired: the border alone puts a triangle above the limit | 2 | 14 | 11 |
| Not repaired for another reason (W2 or W3 did not end) | 0 | 0 | 0 |
| Solves that pass T1s at 1e10 | 19 of 20 | 200 of 204 | 417 of 422 |
So where a repair is possible it ended in 12 of 12 cells. T1 (areas) holds on every solve in this arm too.

## Second route for the repaired cells (risk d of addendum 13) [C]
- `review/2026-12-07-papers/repaired_check.py`, code of its own (numpy's singular values, fractions for the
  sign): in the two cells 9 vertices each moved, none on the border; triangles and border places the same;
  above 1e20: 11 and 13 before, 0 and 0 after; every other cell of those solves identical to the last bit.
- The reviewer's grid map check (`b_check.py`: cover, exact areas, walls, angles, cones) holds on the two
  repaired solves and on the solve that was stuck.
- The repaired cell of `u4` passes by a factor of 4.2 only: its highest T1s energy is 2.37e19 (this script,
  and the reviewer's exact arithmetic: 2.3668e19). The 5.0e18 in the table above is T1f on another triangle
  of the same cell; I first took the two for one quantity computed two ways, and the reviewer corrected it.
  The repair stops as soon as the cell passes, so it passes narrowly: with the limit at 1e10 the same two
  cells end at 8.1e6 and 4.9e8.

## Are the two issues solved in a paper we hold? What was opened, and how
All from the text files made from the PDFs (`/home/claude/papers/*.txt`), today. "Read" means the passage was
read in the text. "Searched" means two keyword searches over the whole text, with the hits read: for the
fifth failure `zero-(length|width|area|arc|chain|cell|patch)`, `degenerate (patch|cell|quad|arc)`, `extended
valence`, `valence 1|2`, `collaps`; for the floor `floating point`, `double precision`, `numerical(ly)
robust|precision|problem`, `exact arithmetic|predicate`, `mantissa`, `multi-precision`, `inverted`, `flipped`.
A paper that was only searched was not re-read, so a passage that uses none of these words is missed. No
figure was looked at. Nothing was taken from a web summary.
| Paper | Opened today | On the fifth failure (a zero cell merged into the cell that surrounds it) | On the floor |
|---|---|---|---|
| Myles 2014 | Read: section 7.2, propositions 3 and 4, limitations | Names it: proposition 4 needs extended valence 3 or more everywhere; below that there is "no guarantee", and what cannot be collapsed is resolved by inserting cones. No procedure for our case | nothing |
| Campen 2015 | Read: section 5, section 7.1.1 | A valid quantization keeps singularities apart; for a strict guarantee it points to Myles' simplification and Tutte per cell. No procedure | nothing on floats |
| Lyon 2019 | Read: section 6.1, appendix A.3 | The T-mesh keeps its cells; arcs are re-embedded by shortest paths; A.3 proves an operator applies for arc types that cannot be collapsed only | nothing |
| Heistermann 2023 | Read: appendix A (yesterday evening's text) | Zero arcs may have an empty embedding; the result depends on the order | nothing |
| Shen 2019 | Read: sections 2.1, 3.1, 3.2, algorithms 1 and 2, definition A.6, figure 5's caption, local smoothing, limitations. Lemma A.11's proof not read | nothing | The cause (Tutte's areas can be exponentially small) and the repair. No guarantee in floats; one failure reported |
| Ebke 2013 (QEx) | Read: sections 1 to 3.1 | nothing | The extractor truncates precision and uses exact predicates; it needs fold-free, not our floor |
| Floater 2003 | Searched: no hit for either | nothing | nothing on floats |
| Finnendahl 2023 | Searched, and read: the abstract and figure 1's caption, the passage on prescribed borders (lines 1644 to 1656 of the text), the comparison and limitations (2655 to 2705) | nothing | Fixes a flipped planar triangulation in exact arithmetic, but cannot keep border vertices in place, which step T needs. Reports that Progressive Embedding (our W) failed on its meshes from tens of thousands of vertices up |
| Bommes 2013 (`igm.txt`) | Searched; read the hits (decimation in the parameter domain by halfedge collapses that may not move a cone) | Not our case: it collapses mesh edges, not cells of length zero | nothing on floats |
| Penner 2025 | Searched; read the hits. The 100-bit fallback was read earlier today | Says of Heistermann 2023 that zero lengths are allowed and "later eliminated"; no procedure | Falls back to a 100-bit mantissa; orientation validated after |
| Lyon 2021 | Searched; read the hits (validity, section on re-parametrization, comparison with strip collapse) | Validity is: no path of length 0 between two singularities. Zero arcs are removed by Lyon 2019 section 6. No procedure of its own | no hit |
| Pietroni 2021, Eppstein 2008 (`motorcycle.txt`), `direct_seamless.txt` | Searched | no hit on our case (the last has cone collapse in field processing, another thing) | no hit, but for one figure caption on flipped triangles near cones |
Verdict. The fifth failure's configuration is named in Myles 2014 and excluded from its guarantee; no held
paper gives the step, so V1 is ours. The floor is Shen 2019's problem and its repair is what was built. Not
held and not checked: Myles 2014's supplement with the proofs, and anything outside these files.

Probe for Campen 2015's validity (`review/2026-12-07-papers/separated.py`): on all 646 solves no two critical
nodes share a layout point. Critical nodes with two walls or fewer: blade 137 of 2,190, `primitives` 48 of
5,384, `closed` 560 of 5,716 (60 of them with only zero cells round them). [M]

## Fresh reviewer (asked to disprove; also asked whether this is in a held paper)
A fresh worker with its own scripts (`/home/claude/ar-work/review_v1w/`, workspace only; `closed` and
`primitives`, not the blade). None of six claims broke. What it found, with what I re-ran myself marked [C]:
- V1 holds for the index order only. The solve that was stuck, under 200 random orders of its strips: stuck
  on 115 with V1 off and on 76 with V1 on; V1 rescues 39 orders and breaks none; in 40 orders V1 fires and
  the solve is stuck all the same ("a strip whose ends are not two points"). [C: its script re-run, same
  numbers.] On 313 other `closed` solves in reversed and two random orders (939 runs) one run is stuck, the
  same solve. So the fifth failure is removed in the order the pipeline uses, not as a property of step Z.
- V1's branch "already waited for" never ran in any run; `handle` lists the strips across both sides once
  and does not look again after the mesh changed (read from the code, not shown by a run).
- Every solve that ends passes its own check of the cells, areas (exact), walls and quad count: the stuck
  solve, 80 random `closed` solves, the two repaired ones, 3 of `primitives`; four planted faults are caught.
- Line G recomputed from the per-solve files: no regression; 3 of 626 rows differ (the stuck solve, the two
  repaired ones). 48 rows re-run identical; 8 rows of before re-made with `fac87186`'s scripts identical.
- The repaired cells: exact energies 2.3668e19 and 5.5719e17; no two triangles overlap (all pairs, exact).
- The border bound: no counterexample in 162,440 exact evaluations for s from 1e-6 to 1e3; attained at the
  equilateral-height apex. All 25 cells not repaired in the stress arm of the two public sets hold a
  triangle the border alone puts above 1e10. On its synthetic cells where a repair surely exists the repair
  failed in 1 of 173 at the limit 1e3 and in 0 of 1,171 at 1e6, 1e10 and 1e20.
- No path found by which `repair` hands back an invalid map (2,563 fuzzed maps, 0 invalid).
- Departures from Shen 2019 that 13a does not name: the 10 rounds after an insertion smooth the two vertices
  and their rings only (the paper reads as the whole mesh); the exact sign is taken only under 1e-9 cells;
  an area of zero counts as failing; the failing set is recomputed each pass; the Hessian is shifted where
  not convex and a phase stops when no vertex moved; figure 5's caption can also be read as "always move
  the vertex put back".
- Not from this addendum, found on the way: border nodes are off their whole-number places by up to 1.4e-14
  in 74 of 80 solves, some outside the rectangle, because `ZeroMaps.run` divides a running total by a
  compensated sum. It is the debt R7 (exact border places); the two repaired cells have none. Not fixed here.
- In a held paper? V1: not found (Lyon 2019 section 6.1 and A.3 and Myles 2014 section 7.2 read; twelve
  other texts by keyword). The border bound: not found (keyword search over all 15 texts).

## Not done
- No proof that step Z ends, and now a measured reason to doubt it: the one solve V1 was written for is stuck
  in 76 of 200 other orders with V1 on. An order rule that holds for every order, or a reading that does not
  depend on the order, is still missing.
- `primitives` and `closed` were not run on the snap and mix10 arms or under the whole gate; their whole-set
  manifests are still those of `80acd186`.
- W in the product (C++); steps S, O, X; R7 (exact border places).

## What would falsify this
- A solve outside the three sets that is stuck with V1, or on which V1's order changes a result that held.
- A cell whose failing triangles have at most one border vertex each and which W does not repair.
- A repaired cell that fails T1 or the reviewer's grid map check, or a border vertex moved by the repair.
- A place of the third corner with an energy below s^2 + 1/s^2 + 2.

## What I did not re-check
- The energies of the 644 solves that needed no repair by the second route (singular values): only the two
  repaired cells and their solves were.
- The stress arm's repaired cells by the second route, except the two cells above.
- Lemma A.11 of Shen 2019 (existence of a valid place): taken from the paper, not verified.
- Whether a narrow pass (2.4e19 against 1e20) is enough for steps S, O and X, which are not built.

## After the report (Kajetan, 16:26): two probes, no rule changed
Asked: whether the repair's working limit can be chosen by the algorithm itself, and whether a held paper
fixes the border places.

Probe `review/2026-12-07-papers/repair_ladder.py` (the pipeline is not changed; the two cells are in `closed`,
so this is a look at test data and any rule made from it needs its own addendum and test). Every cell has a
floor of its own: the highest energy the border alone forces on a triangle with two or three border vertices.
Three ways to end the repair, highest T1s energy after [M]:
| Cell | Tutte | Own floor | Once at 1e20 (addendum 13) | Then smoothed to rest | Ladder down to the floor, then smoothed |
|---|---|---|---|---|---|
| `closed` u4, cell 36 (145 triangles) | 1.6e24 | 4.6e4 | 2.4e19 | 3.7e18 | 4.9e4 (limit 1e6; 2.9 s) |
| `closed` u5, cell 42 (143 triangles) | 6.4e24 | 1.0e4 | 5.6e17 | 2.4e15 | 1.0e4 (limit 1e4; 2.7 s) |
| nested 30 (181 triangles) | inf | 183 | 3.6e17 | 1.4e4 | 444 (limit 1e4; 20 s) |
| nested 60 (361 triangles) | inf | 363 | 1.9e17 | 4.4e14 | 1.1e3 (limit 1e4; 50 s) |
| nested 120 (721 triangles) | inf | 723 | 7.5e16 | 1.7e15 | 2.5e3 (limit 1e4; 126 s) |
The ladder repairs from Tutte's map at 1e20, 1e18, ... and keeps the lowest limit at which the repair ends. On
the two real cells it ends at the cell's own floor (within 7 % and 0 %). Smoothing alone after one repair does
not get there. One replicate each: unconfirmed as a general statement.

Border places. Ebke 2013 (QEx), read again today from the text: section 3.1, algorithms 1 and 2. It is the
published fix for exactly this: coordinates are truncated to a common precision so that the quarter turn and
the whole shift across an edge are exact in doubles, and singular points are put on the whole-number fixed
point of the transition round them. Our rule R7 of 3 Dec (places on a grid of 2^-20 of a cell, nodes set as
whole numbers) is the same idea, written as "ours" and never built; the register's row for QEx says it was
read in full on 1 Dec, so the source was held and not credited. The vendored extractor has it
(`thirdparty/libQEx/src/MeshExtractorT.cc`, `consistent_truncation`; found by search, the function not read).
What QEx does not cover: step T's own premise. A node one ulp outside its rectangle makes the border polygon
not convex (the reviewer: 6 such cells in one solve), and Floater 2003's theorem asks for a convex border.
That part is the first sentence of R7 and is ours to do in step T (cause: `tmesh_zero.py`, `ZeroMaps.run`,
a running total divided by `sum(steps3)`).
