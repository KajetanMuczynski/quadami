# 2026-12-01 · Claude (cloud thread) · RESULT: step 3 proper, a repaired map before rounding does not rescue greedy rounding
- Repos/commits: exp/guide-ring-cycles, build 89bd873f9a6f. Plan `2026-12-01-plan-retarget.md`, committed before the
  runs (one build fix after it, no change of method). Blade, marked lines, fold fallback off, plain + 5 replicates.
| arm | folded faces (24 runs) | runs with 5+ | non-quads | line length followed | largest bad-face count after rounding |
|---|---|---|---|---|---|
| master's lattice, reference | 278 | 14 | 66 | 83 % | 2,693 |
| S1 repair + retarget | 346 | 13 | 18 | 86 % | 1,056 |
| `cones`, reference | 72 | 5 | 0 | 89 % | 222 |
| S2 `cones` + repair + retarget | 58 | 5 | 0 | 91 % | 118 |
| stand-in: `cones` + stiffening | 52 | 3 | 0 | 90 % | 207 |
| S3 `cones` + stiffening + bend split + repair + retarget | 91 | 5 | 12 | 91 % | 383 |
- Gate: passed. In every one of the 72 solves the bad faces of the map the rounding starts from equal what the
  repair left (12, 12 and 0 in all; largest excess 0), and that solve's energy is at most 8e-7: the retargeted
  solve reproduces the repaired map.
- Reading by the plan's lines: THE INPUT IS NOT THE LIMIT. S1 346 (line: 222 or more), S2 58 (58 or more), S3 91
  (58 or more). S2 sits exactly on its line: one folded face fewer and it would read "undecided". The line of 50
  ("a clean input is enough") is not reached by any arm, nor by the stand-in.
- My expectation (S2 between 45 and 60) held; I had not expected S3, the cleanest input (0 bad faces before
  rounding in all 24 runs), to come out worst of the `cones` arms.
- [M] So with a map that is free of bad faces before rounding, greedy rounding still breaks it: up to 383 bad map
  faces after rounding in S3, 118 in S2.
- With step 2 (the whole-island repair after rounding left 298 to 360 and 66 to 73): neither a clean input nor a
  stronger repair afterwards gets the blade under 50. [I] What is left is the choice of whole numbers itself.

## What would falsify this
- A rounding order or batch size under which the retargeted arms fall under 50 (then the greedy rule, not greedy
  rounding as such, is the limit).
- The same test on another model with marked lines reading the other way.

## What I did not re-check
- No second route, no fresh worker; one model, and the replicates are close to one or two samples per target.
- Why S1 and S3 come out worse than their references.
