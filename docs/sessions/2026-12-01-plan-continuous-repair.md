# 2026-12-01 · Claude (cloud thread) · PLAN: milestone 1, can the untangler make the continuous map fold-free?
- Written and committed before any run. Design: https://claude.ai/artifact/ELFn3xfrM3H9N2hYEJ9Fqa (part A).
- Asked (Kajetan): design accepted; start milestone 1.

## What is measured
`--experiment continuous_repair=1`: after the continuous solve, before any integer is fixed, the untangler
(`untangleCover`, unchanged) runs twice on the relaxed cover, once on 2 rings around the bad faces (as it runs today
after rounding) and once over the whole island. After each, the bad faces (flipped or degenerate) and the cones and
regular vertices wound differently from the field are counted, and the cover is put back. Measurement only: the run's
output must not change.

## Runs
- Blade (`axe`, marked lines, fold fallback off), plain + 5 replicates: 24 runs.
- `closed` (no marked lines), plain + 5 replicates.
- Read with `tools/bench/repair_summary.py`.

## Gate (before any reading)
- Every solve has the `repaired_whole_*` keys.
- Blade outputs byte-identical to the fallback-off reference (`7f42cf56cfbd+02708971`, 278 folded). If not, the
  switch changes the run and nothing is read until that is fixed.

## Pass and fail
A run is clean when bad faces, cones wound wrong and regular vertices wound wrong are all 0 after the whole-island
repair. Faces degenerate by the constraints alone (the untangler's "pinned") are counted apart and reported.
- PASS: every run of both sets clean. Parts B to D are built on the map.
- PASS WITHOUT MARKS ONLY: every `closed` run clean, some blade runs not. Next step is the design's fallback for
  part A: release the marked edges near what is left and repeat. Not a pass of the milestone yet.
- FAIL: more than a quarter of the `closed` runs not clean. The untangler is not enough for part A even without
  marked lines; the T-mesh would have to be traced on the cross field (2014) or part A needs another method.
  Between "every" and "a quarter": undecided, look at what is left before going on.
- Also reported, no threshold: whether 2 rings already do it, and the time.

## Where this meets earlier results
- 2026-12-01 instrumented run: 15 collapsed cones and 31 regular vertices wound wrong before rounding (blade, 5,541).
- Earlier ring test (after rounding): 1, 2, 4 rings left 0.24, 0.16, 0.08 of the flips. After rounding the integers
  hold the map; here they are free, so the numbers need not agree.
- The reading log's note that flips before rounding do not separate good runs from bad is not tested here.

## What would falsify a PASS
A clean count that comes from the counting: checked on one run by recounting flipped triangles from a dumped map
with `cone_collapse.py`'s own orientation test, not the solver's.
