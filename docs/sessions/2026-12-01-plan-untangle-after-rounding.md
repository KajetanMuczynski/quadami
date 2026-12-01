# 2026-12-01 · Claude (cloud thread) · PLAN: step 2 of the changed order on the blade, whole-island untangler after rounding
- Written and committed before the runs. Step 2 was run on Dragon_Flail only (1,151 -> 935, island 0 unchanged);
  the step was meant for the blade, where rounding does the damage (52 bad map faces before, 2,693 after, at 5,541).
- Blade (`axe`, marked lines, fold fallback off), plain + 5 replicates. Switch `untangle_whole=1`, alone and with
  `untangle_patience=60` + `untangle_iterations=300`; on master's lattice and on `cover_lattice=cones`.
- References: 278 folded faces and 83 % line length followed (master's lattice), 72 and 89 % (`cones`).
- Reading, as the outside review put it:
  - The folds GO (30 % or fewer: 194 or fewer, 50 or fewer) with line length within 5 points: the repair after
    rounding was the bottleneck, and tracing and quantization buy little on the blade.
  - The folds STAY (within 20 %: 222 or more, 58 or more): with greedy rounding's whole numbers no good map is
    found even by the whole-island repair; the whole numbers are the problem, which is what quantization replaces.
  - Between: undecided.
- Collides with: the patience-only arm of this afternoon (2 rings, patience 60) gave 346 against 278, so patience
  alone made the output worse; both variants are run to keep the two apart.
