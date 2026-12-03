# 2026-12-03: part D, step Z built and run (zero cells removed, the map on the final numbers)

Experiment branch `exp/guide-ring-cycles`, no PR. Plan and rules: `2026-12-02-plan-part-d-realization.md`,
addenda 7 to 9 (all committed before the code; addendum 9 has one change written with the code and before its
first run). Code: `tools/bench/tmesh_zero.py` (step Z, lines Z1, Z2, the map after it), `tools/bench/tmesh_zero_paths.py`
(line Z3). Python reference, part C's final numbers, no mesh extracted, no fold counted: nothing here says the
method lowers folds.

Labels: [M] measured by the repo's scripts, [C] checked by a second route or a reviewer, [I] inferred.

## What was asked and done
- A doc for the talk with prof. Grześkowiak (Claude Docs, Polish) and question 8 added to the full problem
  statement (the winding gap of addendum 8). For the doc one web search was run; of Hemmecke, Onn and Weismantel
  (2007) only the abstract was read.
- Step Z written as addenda 7 to 9 say, run on the blade (three embedding arms) and on both public sets.

## Result in one table [M]
Solves: the traced solves of part C (final numbers). "Stuck" is a solve step Z gives up on, with its reason.

| Set | Arm | Solves (with a zero cell) | Stuck | Z1 holds | Z2 holds (of those read) | T1 on the final numbers | Z3 |
|---|---|---|---|---|---|---|---|
| Blade | split | 20 (20) | 0 | 9 | 20 of 20 | 20 of 20 | 20 of 20 |
| Blade | snap | 20 (20) | 0 | 9 | 20 of 20 | 20 of 20 | 20 of 20 |
| Blade | mix-10 | 20 (20) | 0 | 9 | 20 of 20 | 20 of 20 | 20 of 20 |
| `primitives` | split | 204 (186) | 0 | 204 | 204 of 204 | 204 of 204 | 204 of 204 (19,432 paths) |
| `closed` | split | 422 (405) | 147 | 270 | 274 of 274 | 274 of 274 | 274 of 274 tested |

- Blade: this is the first map on the final numbers. Every triangle of the embedded mesh lies in a cell of
  positive size, the cells are the layout the numbers define (Z2), every cell is mapped onto its rectangle with
  no triangle of area <= 0 (T1), the quads are the quantizer's 54,356, and along 7,376 traced paths the map's
  offsets are the numbers' (Z3, split arm).
- Z1 fails on 11 of 20 blade solves, in one clause: 17 held mesh edges (marked-line pieces) are no longer walls,
  5.74 length units of 4,913.3 held (0.12 %). See "The held pieces" below.
- `closed`: 147 of 422 solves are stuck. 143 for a reason addendum 9 declared stuck before the first run (a
  strip with one layout point at two of its heights), 125 of them on tori (125 of 172 torus solves; 22 of 250
  ellipsoid solves in all), 3 "a strip side that touches itself", 1 "held walls on both sides in one unit". One
  more solve (`ellipsoid_0.15_0.003/quality-t500/u2`) ends but fails Z1's reading: a critical node is left on no
  wall and two cells do not fit their rectangles; cause not established ([I]: walls at a critical node at a
  strip's end are not protected by rule Q1).
- So: on the blade and on `primitives` the route works on every solve; on `closed` it does not get past tori
  as the rule was written. That is a wall of my rule (heights are read from layout points, and on a torus a
  line comes back to its own point), not of the layout. The next version (heights read in order along the side)
  is to be written as an addendum before any code.

## Counts [M]
| | Blade split | Blade snap | Blade mix-10 | `primitives` | `closed` (275 not stuck + parts of the stuck) |
|---|---|---|---|---|---|
| Zero strips removed | 1,011 | 1,011 | 1,011 | 2,572 | 2,970 |
| Cells of size zero both ways (Q4) | 0 | 0 | 0 | 6 | 26 |
| Pieces handed over / triangles | 1,219 / 30,754 | 1,219 / 18,286 | 1,219 / 28,678 | 3,645 / 153,872 | 3,571 / 148,090 |
| Cuts from a node to the kept side | 184 | 184 | 184 | 1,073 | 594 |
| Switches of the kept side (in a unit / at a whole height) | 15 / 9 | 15 / 9 | 15 / 9 | 0 | 4 / 3 |
| Zero stretches contracted | 1,127 | 1,127 | 1,127 | 2,794 | 3,347 |
| Walls carried to another node (Q5) | 1,028 | 1,028 | 1,028 | 2,677 | 3,027 |
| Zero stretches that end in nothing, removed | 99 | 99 | 99 | 117 | 321 |
| Regions refined by Q6 / triangles added | 250 / 46,416 | 417 / 59,588 | 294 / 54,848 | 815 / 596,274 | 988 / 399,332 |
| Triangles mapped | 435,578 | 328,474 | 421,300 | 4,448,994 | 1,977,058 |
| Triangles of area <= 0 | 0 | 0 | 0 | 0 | 0 |
| Triangles under 1e-12 cells / smallest | 12 / 4.7e-16 | 0 / 1.5e-11 | 12 / 4.7e-16 | 45 / 1.1e-13 | 59 / 1.4e-17 |
| Quads, equal to the quantizer's on every solve | 54,356 | 54,356 | 54,356 | 608,079 | 250,652 |

- The strips of the blade are the 1,011 counted in addendum 6. The split, snap and mix-10 arms do the same
  moves (same cuts, same contractions); they differ in triangles only.
- Q6 as replaced in addendum 9 (every inner edge of the region split) is costly on the public sets: 596,274
  triangles added on `primitives` (about 13 % of what is mapped).

## The held pieces [M]; my cause below was DISPROVED by the review (see Review): the loss is step Z's
kept-side choice at strip ends, not forced by the numbers
- 2.0 % of the blade's held length lies on T-mesh edges the quantizer set to length zero (98.07 of 4,913.3;
  728 of 4,348 held edges). Such a piece cannot be a quad edge of its own, whatever step Z does.
- Step Z keeps most of them as walls (as part of a longer stretch). 17 mesh edges (0.12 % of the held length)
  stop being walls: after the strips on both sides were handed over, the piece hangs inside one cell with nothing
  to carry, and the stretch is removed. Fix round 1 of line Z1 was here: my code first refused such a node; the
  rule (addendum 9, general Q5) carries nothing, so the stretch goes.
- Z1 as written fails on these 11 solves and stays failed. Whether held edges may get length zero is a question
  for the numbers (stage 0), not for step Z. Read today in the papers' text (not only abstracts): Campen et al.
  2015 section 9.1 (features: a singularity must not collapse onto a feature edge it is not on; nothing forbids
  a feature edge of length zero) and Lyon et al. 2019 section 6 with appendix A.3 (definitions 6.1, 6.2, the
  three operators, the proof of proposition 6.1; a collapsed arc is embedded onto a point, only border arcs are
  kept on their curve).

## The damages (author's own, not a review) [M]
`tools/bench/review/2026-12-03-step-z/damage.py`, 6 blade solves, split arm. Caught = stuck, or Z1's reading or
Z2 fails.
| Damage | Caught |
|---|---|
| The last zero stretch not contracted | 6 of 6 (reading) |
| Checked against the numbers of stage I | 6 of 6 (Z2) |
| One cell's places turned by one unit | 6 of 6 (Z2) |
| Two cells' names exchanged | 6 of 6 (reading) |
| One cut ends at a node one unit too high | 5 of 5 (reading) |
| One piece of a strip given to a far cell | 6 of 6 (reading) |
| One carried wall whose triangles keep their cell | 6 of 6 (reading) |
| One wall between two cells forgotten | 6 of 6 (reading) |
| The pins of two nodes exchanged | 6 of 6 (reading) |
A tenth ("one cut sent one unit too high, node or not") passes on 3 of 6: there the side has no node at either
height and the vertex found is a correct one ([I]; the node-only form above is always caught).
Most damages are caught by the reading (which uses step Z's own pins and its own layout points), not by Z2.
Z3 with the numbers of stage I: fails on every group (2 solves, 677 of 728 paths do not fit) [M].

## Fix rounds
- Z1, round 1 (named): a node with no wall besides its zero stretch was refused ("cannot move"); all 3 first
  solves were stuck on it. Now it carries nothing and the stretch goes. No second round used.
- Z2, T1, Z3: no fix round. They passed on their first complete run, which is why they went to a reviewer.

## Not as planned
- Addendum 7 named the first reviewer's `gridcheck.py` as the second route for the map. It reads the cells as
  traced and cannot read a mesh whose cells changed. The second route is the new reviewer's own grid-map check.
- Z3's two start frames differ by an unknown quarter turn; paths are compared in groups that share their first
  mesh edge (one quarter turn per group; on the blade every group fixes it uniquely: 100 of 100).

## Open, found here
- P4 is too weak for a side with a tongue: 12 triangles of one blade cell (cell 141 of `quality-t692/u5`, split
  and mix-10) have all corners within 1e-9 of one side of the rectangle and areas of 5e-16 to 7e-13 cells.
  They are positive in exact arithmetic on the float corners, but that is rounding luck, and step O cannot start
  from such triangles. The same on the public sets (45 and 59 triangles under 1e-12). [M] for the numbers, [I]
  for the cause (P4 joins a new midpoint only to the two far corners; in a tongue those lie on the same side).
- Rule Q1 does not protect walls at a critical node that is the end vertex of a strip side (1 solve of `closed`).
- Tori (and any layout where a line passes twice through one point): the reading of heights.
- Z3 was not shown to notice a wrongly wound result: none could be built by me (see the review).

## Review
Fresh worker, own code, blade only (scripts `tools/bench/review/2026-12-03-step-z-review/`, logs in the
workspace; its full report is `tools/bench/review/2026-12-03-step-z-review/REPORT.md`; summary here).
- A (cells are the layout): STANDS. Own reader and own layout, 20 of 20 in both arms, 4,215 cells; the author's
  places equal its own on 4,215 of 4,215; five hand-made wrong states caught by both; none found that Z1+Z2 accept.
- B (valid integer-grid map): STANDS within 3e-14, not exactly. 0 triangles not positive in exact arithmetic;
  a quarter turn and whole shift across all 89,175 / 63,971 wall edges; angle sums at 217,829 / 164,277 vertices
  (1,700 cone vertices). 1,472 of 21,002 cone corners are off whole numbers in the last bits (sum against a
  running total in `ZeroMaps.run`). The 12 tiny triangles: a chain of P4 midpoints 18 deep in one 1 x 1 cell,
  the distance from the side falling about 4.6 times per level; about 4 more levels on a side at coordinate >= 1
  would give an exactly flat triangle ([I], one cell). T1's verdict leaves out three counters (all 0 here).
- C (Z3): STANDS, one blind spot. 7,376 paths reproduced by its own developer; 325 loops have a zero offset.
  Emulated windings: noticed round cones on 173 of 173; not noticed round marked points that are no cones, 8 of 8
  (all 8 touch a held wall, so Z1's held clause would have to see them). No really wound state could be built.
- D (held edges): the count STANDS, my cause is DISPROVED. x = 0 on 17 of 17, but in 17 of 17 the other strip
  side had no held wall in that unit: `held_units` ignores a held piece of length zero at a strip's end, though
  addendum 9 says "a held wall ends there" without excepting the ends. With that piece counted (the reviewer's
  trial, not a finished rule: switches go from 24 to 129) 1 held edge is lost instead of 17, Z1 holds on 19 of 20,
  Z2 and T1 on 20 of 20. Corrections: 14 of the 17 are no walls at the end (length 4.661), 3 are walls again
  without the flag; one zero strip lies beside each piece, not strips on both sides. The rule "carries nothing and
  the stretch goes" (fix round 1) is not in the addenda, which call such a stretch stuck.
- Not covered by the blade: Q4, every mesh-border branch, handles. Not reviewed: the public sets, mix-10, C++.

## What would falsify this
- A solve where Z1's reading and Z2 hold and the cells are not the layout (the reviewer's own reader is the test).
- A triangle of area <= 0 in exact arithmetic, or a wall across which the map is not a quarter turn plus a
  whole-number shift (the reviewer's grid check).
- A result that is valid, passes Z1 to Z3 and is wound differently around a handle (question 8 for the
  mathematicians asks whether that can exist).
- Line F: all of this says nothing about folds in the final mesh until steps S, O and X run.

## What I did not re-check
- No replicates beyond the sets' own (the blade's 20 solves and the public sets are part C's traced solves, plain and 1-ulp
  replicates). The models (`blend` set) were not run.
- Z3 on the stuck solves, and any line on the 147 stuck solves of `closed`.
- The cause given for the held pieces and for the one failed reading on `closed` is inferred, not intervened on.
- Triangle quality after Q6 (thin triangles) was not measured.
- Nothing was compared with the stage-I maps of yesterday; the cell map's solve was split into its own method
  and gives byte-identical output on 2 blade solves, no more was re-run.
