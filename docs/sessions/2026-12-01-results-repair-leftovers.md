# 2026-12-01 · Claude (cloud thread) · RESULTS: the three leftovers of the repair have causes; the models fail milestone 1
- Repos/commits: exp/guide-ring-cycles 28fe3c22 (build 92fa37b63be0). Plan and addendum:
  `2026-12-01-plan-repair-leftovers.md`, each committed before its runs. Plain + 5 replicates everywhere.
- Counts by `repair_summary.py`, folded faces by `run_summary.py`, line length by `line_coverage.py`.
- All counts are the solver's own (one route). No fresh worker. Nothing here is on master.

## Blade (24 runs, marked lines, fold fallback off)
| arm (run folder) | clean before rounding, after the whole-island repair | bad faces left | cones wound wrong left | forced-flat faces | folded faces in the output | line length followed |
|---|---|---|---|---|---|---|
| milestone 1 (`2fdc91bbf1ee+47064230`) | 6 | 24 | 18 | 12 | 278 | 83 % |
| bend split (`+7798ceab`) | 14 | 13 | 17 | 0 | 322 | |
| patience 60 (`+df92d619`) | 7 | 11 | 6 | 11 | 346 | |
| bend split + patience (`+9b301a33`) | 18 | 0 | 6 | 0 | 352 | 81 % |
| stiffen 5 (`+17eb9952`) | 3 | 52 | 21 | 11 | 181 | 86 % |
| stiffen 5 + `cones` (`+a2925206`) | 6 | 40 | 12 | 10 | 52 (reference 72) | 90 % (89 %) |
| stiffen 10 + `cones` (`+510f205a`) | 6 | 48 | 12 | 12 | 51 | 89 % |
| all together (`+adbe2ec0`) | 21 | 0 | 3 | 0 | 131 | 87 % |
Relaxed cover before any untangler, cones wound wrong: 367 without stiffening, 25 with 5 rounds, 13 with `cones`
too; bad faces 940 -> 153 -> 133. Every run used all the stiffening rounds it was given.

## Against the plan
- Arm 1, bend split: PASS. Forced-flat faces 12 -> 0 on the blade (136 triangles split), 49 -> 0 on `closed`.
- Arm 2, patience: PASS. All five runs at 692 that kept flipped faces reach 0; the untangler needed up to 27 rounds
  and was stopping at 11. No target got worse in the repair.
- Arm 3, stiffening: PASS on its own line (367 -> 25, 93 % fewer cones wound wrong in the relaxed cover).
  The review's line (50 folded faces or fewer at 80 % line length) is NOT reached: 52, and 51 with 10 rounds.
- `closed` with bend split and patience (`92fa37b63be0+8e11e260`): 459 of 468 runs clean (404 before), 12 bad faces
  (87), 2 cones wound wrong (27). Output: 311 folded faces against 320, 2 non-quads against 0.
- The three models (`2fdc91bbf1ee+47064230/blend`, 36 runs): 0 clean. Bad faces 40,119 -> 21,020 after the
  whole-island repair, regular vertices wound wrong 24,404 -> 13,517, cones 2,073 -> 530, 102 forced-flat faces.
  As expected worse than the blade; far worse than I expected.

## What the three leftovers are
1. [M] Forced-flat face: a sliver triangle holding a 33 to 38 degree bend of a marked line, both edges on one
   isoline. Splitting its third edge removes all of them.
2. [M] Cones one turn short are a compromise of the least squares, not something forced: weighting the faces around
   bad ones 4 times more per round takes 93 % of them away. Upstream never had the 2009 paper's stiffening.
   [M] What stays after everything on the blade: 3 runs with one cone at 0.5 pi and no flipped triangle, the state
   the untangler cannot see.
3. [M] Giving up: the patience of 10 rounds was set for the repair after rounding and is too short before it.

## What did not follow [M]
- A cleaner map before rounding did not give a better mesh after greedy rounding: bend split and patience leave the
  output at 322 to 352 folded faces against 278 (no better, perhaps worse; one target can move these sums), and
  adding them to stiffening + `cones` gives 131 against 51.
- Only stiffening improved the output: 278 -> 181 on master's lattice, 72 -> 52 on `cones`.
- The repair is a measurement: the rounding starts from the relaxed (or stiffened) cover, not from the repaired one.
  "Repair, then round" in the strict sense is still not run.

## What would falsify this
- Zero-area triangles counted from a dumped map disagreeing with the forced-flat count of 0.
- Stiffening's gain on the output not holding on `closed`, `cad` and the models (not run).
- The patience result reversing with the bend split off at other targets.

## What I did not re-check
- No second route for any count; no fresh worker; smallest-triangle values only glanced at (smallest determinant
  after the repair 0.0007 in the patience arm).
- Why bend split and patience do not help the output, and which of the two costs more.
- What is wrong on the three models. The whole-island untangler after rounding (the test of part D). The 2015 PDF.
