# 2026-12-01 · Claude (cloud thread) · RESULTS: milestone 1 undecided; the whole-island untangler clears most of the continuous map, not all
- Repos/commits: exp/guide-ring-cycles 9f087241 (build 2fdc91bbf1ee). Plan: `2026-12-01-plan-continuous-repair.md`,
  committed before the runs. Read with `tools/bench/repair_summary.py`. Plain + 5 replicates on both sets.
- Run folders: `2fdc91bbf1ee+47064230` (blade, fallback off), `2fdc91bbf1ee+0b4a1de4` (`closed`).

## Gate: passed
Every solve measured (0 of 24 and 0 of 468 without the keys). All 24 blade outputs byte-identical to the reference
`7f42cf56cfbd+02708971`. [M]

## Counts, summed over the runs [M, the solver's own orientation test, one route]
| set | stage | clean runs | bad faces | cones wound wrong | regular wound wrong |
|---|---|---|---|---|---|
| blade, marked lines (24) | relaxed cover | 0 | 940 | 367 | 534 |
| | untangler, 2 rings | 1 | 93 | 63 | 50 |
| | untangler, whole island | 6 | 24 | 18 | 6 |
| `closed`, no marked lines (468) | relaxed cover | 212 | 9,431 | 529 | 7,963 |
| | untangler, 2 rings | 341 | 372 | 189 | 169 |
| | untangler, whole island | 404 | 87 | 27 | 32 |
Time in both repairs together: 77 s over the 24 blade runs, 18 s over the 468 `closed` runs.

## By the plan: UNDECIDED
Not a pass (not every run clean). Not a fail (64 of 468 `closed` runs not clean, 14 %, under the quarter).

## What is left
`closed`, the 64 runs: 38 have only faces the constraints themselves force flat (the untangler's "pinned": all three
corners on one hard isoline), 21 of them with a regular vertex wound wrong beside it; 25 have bad faces beyond those;
1 has no bad face and a winding still wrong. All 64 are on thin ellipsoids and thin tori (9 of 13 meshes); 4 meshes
are clean in every run.
Blade, the 18 runs: 6 (all at 2,770) have exactly the one forced-flat face; 6 (all at 5,541) have no bad face at all
but one cone and one regular vertex wound wrong; 6 (all at 692) have 1 to 4 bad faces and up to 3 cones.

## What follows for the design
- [M] "No flipped triangle" is not enough as the contract of part A: 7 runs have every triangle the right way round
  and a cone with the wrong angle. The winding has to be part of the check.
- [M] Faces forced flat by the constraints make a clean map impossible whatever the repair does: 49 on `closed`,
  12 on the blade. [I] They come from hard edges (sharp rims here, marked lines on the blade); not looked at.
- [I] Two rings are not enough before rounding; the whole island is affordable.

## What would falsify this
- A recount of the repaired maps with separate orientation code giving other numbers.
- The forced-flat faces turning out to be something other than three corners on one hard line.

## What I did not re-check
- One route only (the solver's own counts); no fresh worker. No claim of a pass is made.
- Where the forced-flat faces are, and what the 25 + 6 runs with other leftovers have in common.
- Sets other than these two; the untangler's settings (alignment 10) were not varied.
