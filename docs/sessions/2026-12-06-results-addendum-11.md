# 2026-12-06: results of addendum 11 (rules S1 to S4, the test for the fifth failure)

Experiment branch `exp/guide-ring-cycles`, no PR. Asked (Kajetan, 16:53): "Do a test for the last rule, and fix
the 4 failures". Plan: addendum 11 in `2026-12-02-plan-part-d-realization.md`, written before any code. Builds on
`2026-12-06-why-the-failures.md`. Code: S1 `1ed24336`, S2 `e346ba6e`, S3 `52623c50`, S4 `3614cf63`, probes
`576439d0` and this commit. Labels: [M] measured, [C] checked by a second route, [I] inferred.

Read for this note: nothing new. No paper was opened in this part of the session; what is said of Lyon 2019 and
Shen 2019 comes from my notes of 1 to 3 December, not from the PDFs again.

## Result in one table (split arm, every solve of each set) [M]
| | Blade (20 solves) | `primitives` (204) | `closed` (422) |
|---|---|---|---|
| Stuck | 0 | 0 | 1 |
| Z1 (marked walls kept, cells sound) | 20 | 204 | 420 |
| Z2 (reading equals the layout), of those read | 20 of 20 | 204 of 204 | 421 of 421 |
| T1 (no map triangle of area zero or less) | 20 of 20 | 204 of 204 | 421 of 421 |
| T1f (floor: energy at most 1e20) | 19 of 20 (12 triangles above) | 190 of 204 (33) | 417 of 421 (49) |
| Line G (no solve that held a line before the addendum fails it now) | holds (gate, three arms) | holds | holds |

Start of the day on `closed`: stuck 147, Z1 270, Z2 and T1 274 of 274. The two `closed` solves that fail Z1:
the stuck one, and `ellipsoid_0.15_0.003/quality-t150/u2`, which loses one held wall where both sides of one
unit are held (the rule says which side wins; counted, by rule). Sources: `tmesh_zero.py --map --runs` on each
set, `tmesh_floor.py`, and for the blade also the whole gate (17 members green after `--update`; Z1 20 of 20 on
all three arms, Z3 unchanged, the reviewer's reader finds 0 held edges that are no walls, was 1).

## The four failures and the fifth
| Failure (as proven in `why-the-failures`) | Rule | Result | Verdict |
|---|---|---|---|
| A marked wall lost because of the kept side (blade 1 solve, `closed` 1 solve) | S3 | Blade Z1 19 -> 20 of 20 on all three arms; `closed` that solve holds | fixed [M] |
| "No room for a switch" (no pin at that height on one side) | S1 | no solve is stuck on it on any set | fixed [M] |
| Torus fails Z2 because the reading takes the first fitting turn | S2 | Z2 holds on every solve that is read, all three sets | fixed [M] |
| Map triangles too thin (T1 folded on one `closed` solve; floor T1f) | S4 | S4 changed nothing that was measured. T1 holds everywhere now, but through S3's other handovers, not through S4. T1f fails on the same solves as before | **not fixed** [M] |
| "A strip whose ends cannot be read" (`closed`, 1 solve) | trial only | passes under 14 of 22 orders | cause found, no rule yet [M] |

## S4 did not fix the floor, and why [M]
Blade, `quality-t692/u5`, cell 141 (1 x 1; 75 triangles; border vertices per side 5, 5, 9, 20), probe
`tools/bench/review/2026-12-06-failures/why_thin.py`:
- Before and after S4 the same 12 triangles are above 1e20 (highest 2.26e23).
- The same system solved in exact rational arithmetic: 0 triangles of area zero or less, and **the same 12 above
  1e20**. For the floor the cause is the system, not double precision. (For T1, area zero or less, double
  precision was the cause; that finding of `why-the-failures` stands.)
- Where they are: all 12 next to side 3, 6 to 8 vertex steps from every border vertex that is not on side 3.
  Exact heights above side 3 by step: 0.66, 3e-3, 1.5e-4, 2.4e-6, 6e-8, 1e-9, 1e-11, 2e-13 (medians). About 30
  times smaller per step. In a map where every inner vertex is the mean of its neighbours, a vertex's height above
  a side is at most the chance that a random walk from it leaves the cell elsewhere, so a part of the cell that
  is closed in by one side has heights that fall geometrically with its depth.
- What that part is: 18 mesh triangles with all three corners on side 3; 17 of them belonged to zero cell 138
  (size 2 x 0) before step Z. Step Z handed that piece into cell 141 **through a single edge** (the one wall
  138 and 141 shared); the other 18 edges of its outline are walls against cell 139 and now lie on side 3. The
  only inner vertices there are P4's midpoints (18 of the 36 corners of the thin triangles).
- Intervention (`trial_side.py --flip 138`): the free half units of zero cell 138 keep the other side, nothing
  else changed. The floor holds (0 above 1e20, highest 6.0e14); Z1, Z2, T1 and the reviewer's reader hold.
- Mean value weights instead of equal weights (trial in memory): worse, 18 triangles.

Second route, the public sets (`why_thin.py` on every solve) [C]:
| | Solves failing T1f | Thin triangles | Still above 1e20 when solved exactly | Depth, steps | Deep part came from zero cells |
|---|---|---|---|---|---|
| `primitives` | 14 (cone 6, cylinder 2, cylinder_v64 6; all at t5000) | 33 | 6 of 6 (6 cells small enough to solve exactly; 8 too large) | 6 to 10 | all 180 triangles with three corners on the one side |
| `closed` | 4 | 49 | 49 of 49 | 6 to 13 | 47 of 47 such triangles; in the fourth cell there are none of that kind, and 97 of its 102 deep triangles came from zero cells |

So the same on all three sets: a piece of a zero cell, handed into a neighbour through a narrow opening, with
the rest of its outline on one straight side. One `closed` cell shows it is not only "all corners on one side":
there the piece has inner vertices of its own and is still squeezed (26 triangles, 9 to 13 steps deep).

What addendum 11 said about the cause ("chains of P4 midpoints") was half right: the thin triangles do hang on
P4's midpoints on the blade, but the number of rounds was never the cause, so S4 could not help. S4 stays in the
code (one round, ends by construction; no measured change, fast gate green).

Trial of an obvious rule, **failed** (`trial_side.py --long`, blade, 20 solves): every free half unit keeps the
side that is shorter on the surface inside that half unit. It fixes `quality-t692/u5` and breaks three others:
T1f 17 of 20 against 19 of 20 as coded (Z1, Z2, T1, reviewer's reader 20 of 20 both ways). It changed 106 to 177
of the free choices per solve. Not a fix.

T1 once more, exactly [M]: `tmesh_floor.py` now takes the sign of the area of every map triangle under 1e-9
cells exactly from the stored doubles. At zero or less: blade 0 of 27, `primitives` 0 of 318, `closed` 0 of 162.
So T1 holds on the doubles themselves, not only as computed in doubles.

## The fifth failure: it is the order [M]
`trial_order.py`, `closed`, `ellipsoid_0.4_0.003/fast-t150/u4`, zero cells handled by index, in reverse and in
20 random orders (seeds 1 to 20), each run judged by Z1, Z2, T1 and the reviewer's own reader:
- 14 of 22 orders pass everything; 8 are stuck (7 "a strip whose ends cannot be read", 1 "a strip side that
  touches itself").
- With `--watch 34,35,54` (the three zero cells of `why-the-failures`): every one of the 14 passing orders
  handles cell 54 before cell 34; every one of the 8 stuck orders handles 34 before 54. Cell 35's place does not
  matter.
So the numbers are sound and the failure belongs to our order: a zero strip is handed into another zero strip
that has not been handled yet. [I] A rule "the receiving zero cell first" would pass this solve; it is not
written and not run.

## Side effects, said plainly
- Two of the author's damage controls catch less on the blade's three solves: "one cell's places turned by one
  unit" 3 -> 2 of 3, "one cut sent one unit too high, node or not" 2 -> 1 of 3. [I] The first is S2 by
  definition (a quarter turn of a square cell's places is one of the turns Z2 now tries, and the mesh is the
  same); the second is named in `damage.py` itself as possibly no damage. Neither was looked at case by case.
  The reviewer's mutations are unchanged.
- On the open-cylinder fixture "pins of two nodes exchanged" is no longer caught by Z2 (since S2; in the S2
  commit message).

## Not done
- No rule for the floor and none for the order (they would be addendum 12; nothing is written in the plan).
- The whole-set manifests `gate/expected-primitives.json` and `expected-closed.json` are still those of
  `80acd186` (before rule R2). The three arms, Z3 and the reviewers' checkers were not run on the whole public
  sets after S1 to S4; only the split arm was (table above). The blade was run under the whole gate.
- R7 (exact border places, line T2), steps S, O, X, line F, a proof that step Z always ends: untouched.
- No fresh reviewer has seen S1 to S4.

## What would falsify this
- A thin triangle (above 1e20) in a cell with no piece of a zero cell in its deep part. Not seen in 19 cells.
- A solve where handing the piece to the other neighbour (as `--flip`) does not lift the floor. Tested on one
  cell only (blade 141).
- A stuck order with cell 54 before 34, or a passing one with 34 before 54, on the `closed` solve.
- A marked wall lost on the blade under any arm; a solve of `primitives` or `closed` that held Z1, Z2 or T1 in
  the manifests of `80acd186` and fails it now.

## What I did not re-check
- The `--flip` intervention on the public cells (their zero cells are named in the probe's output; not run).
- Why `--long` breaks three blade solves.
- The decay rate "about 30 per step" is read off one cell; the other cells were not tabulated.
- Stuck, Z1, Z2, T1 on the snap and mix10 arms of the public sets after S1 to S4.
- The exact solve of the 8 `primitives` cells with more than 120 inner vertices.
