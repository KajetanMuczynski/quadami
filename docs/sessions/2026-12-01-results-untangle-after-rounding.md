# 2026-12-01 · Claude (cloud thread) · RESULT: step 2 on the blade, the folds stay with the whole-island untangler after rounding
- Repos/commits: exp/guide-ring-cycles, plan `2026-12-01-plan-untangle-after-rounding.md` committed before the runs.
  Blade, marked lines, fold fallback off, plain + 5 replicates. `run_summary.py`, `line_coverage.py`.
| arm | folded faces (24 runs) | runs with 5+ | non-quads | line length followed |
|---|---|---|---|---|
| master's lattice, reference | 278 | 14 | 66 | 83 % |
| + whole-island untangler after rounding | 360 | 15 | 50 | 82 % |
| + the same with patience 60 | 298 | 13 | 66 | 84 % |
| `cones`, reference | 72 | 5 | 0 | 89 % |
| + whole-island untangler after rounding | 66 | 5 | 4 | 90 % |
| + the same with patience 60 | 73 | 6 | 10 | 90 % |
- By the plan: the folds STAY on both lattices (lines: 222 or more, 58 or more). [M]
- Reading as written beforehand: with the whole numbers greedy rounding chose, even a repair over the whole island
  finds no better map; the whole numbers are the problem. That is the case for replacing the rounding. [I]
- Largest count of bad map faces after rounding is unchanged (2,693; 222): the switch acts after rounding, as meant.

## What would falsify this
A repair after rounding that is not the untangler (the 2015 paper's constrained solve) clearing the same maps.

## What I did not re-check
- No second route, no fresh worker; one model. Step 3 in its strict form (the energy aimed at the repaired map,
  then greedy rounding) is still not built; stiffening is its stand-in (278 -> 181, 72 -> 52).
