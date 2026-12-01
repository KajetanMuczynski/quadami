# 2026-12-01 · Claude (cloud thread) · RESULTS against the two fixed plans: the standard lattice for the cover
- Repos/commits: exp/guide-ring-cycles; builds c9f2dfda (`cover_lattice=points`) and fc6dbb71 (`cover_lattice=cones`).
  Plans: `2026-12-01-plan-cover-lattice.md`, `2026-12-01-plan-cover-lattice-2.md`, both committed before their runs.
- Counts by `tools/bench/run_summary.py` and `tools/bench/euler_diff.py`; plain + 5 one-ulp replicates unless said.
  Blade = private set `axe` (4 targets x 6 inputs). A fresh worker recounted the blade and model tables with its own code.

## Verdicts
| test | `points` (plan 1) | `cones` (plan 2) |
|---|---|---|
| T0 build identity | pass (278 / 14 / 3 / 66) | pass (same) |
| G same relaxed problem | not planned | FAILED by its letter in 2 of 24 runs -> void by the plan; continued anyway, see below |
| T1 validity | pass (1 traced, 24 non-quads; cones integer, both parities) | pass (0 traced, 0 non-quads; same) |
| T2 blade folded faces, fallback off | FAIL: 1,061 (baseline 278); with 40 batches 647 (130) | PARTIAL: 72; with 40 batches 71 (pass was <= 65) |
| T3 all four blade lines kept | FAIL: 5 of 24; combination 7 of 24, 5 of 12 | PASS alone: 17 of 24 (master 2), whole axe 8 of 12 (2); combination 17 and 8, below the 21 asked |
| T4 Kajetan's models | FAIL | FAIL by its letter (one model 5.6 points worse at 20,000, one unmoved) |
| T5 no harm | FAIL (`cad` folded 51 -> 74) | FAIL: `closed` non-quads 0 -> 12; corpus (plain inputs only) folded 33 -> 51 and one open mesh changes topology |

## The gate that failed (plan 2, G)
Continuous energy against the no-switch arm: median 1.2e-6, but 17 % and 15 % in two runs (1,385 quads, u0 and u5).
In both the baseline's first attempt was replaced by the sharp-edge rerun (`sharp_edges_dropped` 1 against 0), so the
two arms recorded different problems there. In the 20 runs where both arms took the same path the largest difference
is 4.1e-6; ridge 2.7 times the baseline's (median), 8.1 at most. [M]
- The gate was badly specified: it did not allow for the fallback path. By the plan's own rule the test is void.
  I continued because the two runs are explained and the other 20 agree; everything below for `cones` stands on that.
- Correction to plan 2's reasoning: it quoted "continuous energy off by up to 17 %" for `points` as a sign of a
  different relaxed solve. Those are the same two runs and the same cause. For `points` the same-path maximum is
  2.6e-3. The ridge (median 37 times, up to 710 times the baseline's) and the doubled elimination fill were real.

## T2: blade, fallback off (24 runs)
| arm | folded | runs with 5+ | non-quads | traced runs | largest rounded flips | energy ratio 2.5+ |
|---|---|---|---|---|---|---|
| baseline | 278 | 14 | 66 | 3 | 2,693 | 9 |
| `round_batches=40` (11-30) | 130 | 11 | 20 | 3 | 890 | 4 |
| `points` | 1,061 | 19 | 24 | 1 | 6,671 | 18 |
| `points` + 40 batches | 647 | 16 | 148 | 7 | 3,126 | 13 |
| `cones` | 72 | 5 | 0 | 0 | 222 | 1 |
| `cones` + 40 batches | 71 | 6 | 6 | 1 | 185 | 0 |

- [M] `points` and `cones` are the same lattice. They differ only in which variables the elimination leaves for the
  rounding to step on: 1,061 against 72 folded faces. The basis the greedy rounding works in matters more than
  anything tried on 11-30.
- [M] `cones` against the baseline, per run: fewer folded faces in 17, more in 4 (by at most 3), equal in 3; median
  6 -> 2; quads 64,206 -> 62,576. By target: 40 -> 24, 23 -> 5, 32 -> 31, 183 -> 12.
- [C, fresh worker] Totals, per-run pairs, non-quads, traced runs and the line counts reproduce with its own code; its
  own fold count from out.obj matches report.json in 47 of 48 runs. Its independent measure (quads facing against the
  input surface) gives 138 -> 61 overall but 16 -> 18 at 692 quads and 5 -> 11 at 1,385: the gain is unambiguous only
  at 5,541. Four baseline runs carry 170 of the 278. u2 and u3 behave almost alike: about five independent replicates,
  one mesh.
- [M] Careful rounding adds nothing on top of `cones` (72 -> 71). A floor stays: 5-6 of 24 runs with 5 or more folded.
- [I] Not separable here: "finer lattice" from "cones as the rounded integers". The even lattice cannot be written in
  the cone basis with per-variable periods.

## T3: lines kept, fallback on
Blade all four lines kept: master 2 of 24 (81 % of lines dropped), `cones` 17 (18 %), `cones` + 40 batches +
`mark_turns=1.0` 17 (12 %); the two older switches without `cones` reached 21. Whole axe: 2, 8, 8 of 12.
Same-build no-switch control: identical to master (2 of 24, 2 of 12). [M]
- [M, fresh worker] With the fallback on `cones` has more folded faces on the blade than master (32 against 17) and
  fewer non-quads (0 against 8): the lines it keeps are no longer hidden by the fallback.

## T4: Kajetan's models (`blend`, marked lines dropped at 5,000 / 20,000 quads)
| model | master | `points` | `cones` | `cones` + 40 batches + mark_turns |
|---|---|---|---|---|
| Dragon_Flail | 37 % / 38 % | 5 % / 48 % | 22 % / 32 % | 5 % / 28 % |
| pCylinder1 | 46 % / 39 % | 54 % / 39 % | 46 % / 39 % | 49 % / 46 % |
| sword_piece_2 | 40 % / 0 % | 41 % / 3 % | 10 % / 6 % | 5 % / 0 % |

Same-build no-switch control: identical to master on all six rows.
- [M] `cones`: no model more than 5.6 points worse, two better at 5,000 by 15 and 30 points, pCylinder1 unmoved. The
  fail is the sword at 20,000 (0 -> 10 of 180 lines, all in one run) and pCylinder1 not improving.
- [M] pCylinder1 does not respond to any rounding or lattice change in either direction: its losses are not made here.
- [M] Folded faces and non-quads on these models are mixed: Dragon_Flail 20,000 folded 84 -> 142, sword 5,000
  35 -> 71, non-quads over the set 360 -> 468. Unmarked versions (`blend_plain`, 5 models): folded 2,009 -> 2,012.
- [fresh worker] Most marked islands of these models count no chains at all ("too dense"), so the percentages rest on
  a minority of islands.

## T5: no harm
| set | folded base -> `cones` | non-quads | Euler changes |
|---|---|---|---|
| `cad` (144 runs) | 51 -> 32 | 0 -> 4 | 0 |
| `closed` (468) | 320 -> 214 | 0 -> 12 | 1: torus_0.03 fast 150 u5, 2 -> 0 (the baseline lost the hole, `cones` keeps it) |
| `primitives` (204) | 0 -> 0 | 0 -> 0 | 0 |
| `turnbands_plain` (48) | 104 -> 79 | 125 -> 68 | 0 |
| corpus, plain inputs only (72), unconfirmed | 33 -> 51 | 14 -> 4 | 4, all demosthenes (open mesh): 1 -> -1 or -3 |

- The six-replicate corpus runs were stopped (about three hours for both arms on this machine); the plain inputs
  ran instead. One replicate: unconfirmed, out of conclusions.
- [I] demosthenes has an open boundary. The switch puts only closed-wheel cones on integer points; boundary vertices
  with a turn are not handled. Not tested.
- Prediction for the bands (within 20 %) was off: -24 %.

## What stands
- [M] On the blade the rounding damage and the dropped lines fall by about three quarters with one switch and
  default rounding. [M] It is not a general fix: T4 and T5 fail, one of three models does not move.
- [M] Which integers the rounding steps on decides between the worst and the best result of this whole thread.
- The 11-30 line "[I] the floor is the period-2 lattice" is neither confirmed nor rejected: a floor of about 70
  folded faces stays with the finer lattice.

## What would falsify this
- `cones` on a second marked model with close lines showing no gain over its baseline.
- A variant that keeps the even lattice but changes the kernel variables reaching the same 72: then the basis alone,
  not the lattice, carries the gain.

## What I did not re-check
- Corpus with replicates; every other public set; cpu time (the `points` solve built 6 times slower once).
- Whether `cones` alone explains T3 and T4, or the changed non-quad and trace counts do.
- metrics.py; the add-on.
