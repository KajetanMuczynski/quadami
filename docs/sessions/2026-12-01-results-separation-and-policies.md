# 2026-12-01 · Claude (cloud thread) · RESULTS: cone separation fails with greedy rounding; three line policies measured
- Repos/commits: exp/guide-ring-cycles 37ff1ea1 (`cone_separation`), 6c85890d (`marked_allowance`). Plans:
  `2026-12-01-plan-cone-separation.md`, `2026-12-01-plan-marked-line-policies.md`, both committed before their runs.
- Counts by `tools/bench/run_summary.py`; line length by `tools/bench/line_coverage.py`. Plain + 5 replicates.

## Cone separation (Bommes et al. 2013, section 3.3), blade, fold fallback off, 24 runs
| arm | folded | runs with 5+ | non-quads | traced | largest rounded flips |
|---|---|---|---|---|---|
| even lattice (reference) | 278 | 14 | 66 | 3 | 2,693 |
| even + separation | 292 | 16 | 62 | 4 | 2,162 |
| `cones` (reference) | 72 | 5 | 0 | 0 | 222 |
| `cones` + separation | 122 | 8 | 12 | 1 | 1,115 |
- Gate passed: separations in 23 and 24 of 24 runs (median 7 pairs, up to 32), 98 % kept as bounded variables.
- FAIL on both lattices: no effect on the even one (292 against 278), worse on `cones` (122 against 72).
  No follow-up runs, as planned.
- [I] The paper uses these conditions as cuts for a branch-and-cut solver that searches the integers globally. Here
  a bounded pair is fixed first and the greedy rounding carries on around it. Not tested which of the two matters.

## Three policies for marked lines (lines kept / folded faces / non-quads, all runs of the set)
| set | lattice | keep | balanced | clean |
|---|---|---|---|---|
| blade (24) | even | 100 % / 278 / 66 | 19 % / 17 / 8 | 7 % / 8 / 8 |
| blade | cones | 100 % / 72 / 0 | 82 % / 32 / 0 | 36 % / 3 / 0 |
| whole axe (12) | even | 100 % / 296 / 0 | 54 % / 11 / 0 | 44 % / 5 / 0 |
| whole axe | cones | 100 % / 21 / 0 | 88 % / 12 / 0 | 67 % / 0 / 0 |
| Dragon_Flail 5,000 (6) | even | 100 % / 801 / 0 | 63 % / 699 / 0 | 51 % / 700 / 0 |
| Dragon_Flail 5,000 | cones | 100 % / 671 / 12 | 78 % / 637 / 10 | 62 % / 632 / 10 |
| Dragon_Flail 20,000 | even | 100 % / 350 / 0 | 62 % / 84 / 0 | 55 % / 66 / 0 |
| Dragon_Flail 20,000 | cones | 100 % / 328 / 217 | 68 % / 142 / 46 | 48 % / 95 / 46 |
| pCylinder1 5,000 | even | 100 % / 377 / 109 | 54 % / 254 / 102 | 52 % / 250 / 102 |
| pCylinder1 5,000 | cones | 100 % / 314 / 126 | 54 % / 195 / 144 | 48 % / 188 / 147 |
| pCylinder1 20,000 | even | 100 % / 993 / 304 | 61 % / 867 / 258 | 58 % / 865 / 258 |
| pCylinder1 20,000 | cones | 100 % / 996 / 263 | 61 % / 851 / 268 | 61 % / 851 / 268 |
| sword_piece_2 5,000 | even | 100 % / 56 / 6 | 60 % / 35 / 0 | 46 % / 29 / 0 |
| sword_piece_2 5,000 | cones | 100 % / 71 / 0 | 90 % / 71 / 0 | 52 % / 56 / 0 |
| sword_piece_2 20,000 | even | 100 % / 106 / 0 | 100 % / 106 / 0 | 88 % / 81 / 0 |
| sword_piece_2 20,000 | cones | 100 % / 90 / 0 | 94 % / 87 / 0 | 59 % / 62 / 0 |
- By the plan each policy differs from its neighbour by 10 points of lines kept or 30 % of folded faces on at least
  two of the four judged models: all three are worth a place. The expected order holds everywhere.
- [M] On Dragon_Flail at 5,000 and on pCylinder1 the folded faces barely depend on the policy: they do not come
  from the marked lines (the unmarked versions fold as much).
- Same-build controls: the balanced arms repeat the earlier builds exactly on the blade and the whole axe.

## Line length that output edges really run along (blade, 24 runs; measured on out.obj)
| lattice | keep | balanced | clean |
|---|---|---|---|
| even | 83 % | 40 % | 35 % |
| cones | 89 % | 76 % | 46 % |
- [M] The solver's "lines kept" is confirmed by the geometry but overstates the gain: 19 % -> 82 % of lines kept is
  40 % -> 76 % of line length followed. [M] Even with every line kept, 11-17 % of the length has no edge along it.

## Where the field asks for a valence-2 vertex (the one instrumented run, saved files)
4 of the 7 sit on a marked vertex where the line turns by 145, 145, 100 and 97 degrees; 1 on a loose end of a marked
line; 2 within two quad edges of a line. The 2 valence-6 requests: a junction of three marked lines, and a 34 degree
kink with four feature edges. The blade's marked lines have 62 turns over 45 degrees, 18 over 100. [M, one run]

## Read: Integer-Grid Maps (2013, from Kajetan)
Two separate problems: flips of the continuous map, which stiffening or bounded distortion handle, and singularities
snapping onto one lattice point at greedy rounding, which they do not; the authors doubt a greedy snapping can be made
to guarantee a valid map. Their table: stiffening removes the degenerate faces at fine sizes for 3-40 times the run
time and fails at coarse ones.

## What would falsify this
- Separation with the pairs fixed last, or inside a search over both signs, helping where this did not.
- The policy order breaking on a model with different marked lines.

## What I did not re-check
- No fresh worker on these tables. `line_coverage.py` is mine, not an independent recount, and was run on the blade only.
