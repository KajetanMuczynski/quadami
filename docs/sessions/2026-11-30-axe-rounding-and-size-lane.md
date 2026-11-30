# 2026-11-30 · Claude (cloud thread) · The axe fails at rounding; the size fix is a trade on the cad set
- Repos/commits: exp/guide-ring-cycles 7ece7d0 (switches `round_lookahead`, `size_grade`; off by default); baseline
  master 76a81ac. Follows `2026-11-30-turning-crease-size-field.md`.
- Asked (Kajetan): check what happens on the axe instead of guessing; run the full check of the size fix.
- Runs: `ab.py run`, plain + 5 one-ulp replicates. Predictions were written before each of the three tests (lane, lookahead, graded size); all three failed.

## The axe (private; blade alone, its 4 marked lines, 4 targets x 6 inputs = 24 runs)
Measured [M], marked run with the fold fallback off:

| | flipped triangles of the map | |
|---|---|---|
| continuous solve | 26-55 in every run | as without marks (49, 75 in two single runs) |
| after rounding | 46-2,693 | energy 1.3-9.6 times the continuous one |

Folded faces in the output follow the rounding: energy ratio up to 1.5 -> 0-3 folded (one run 10); 2.5 or more
(9 of 24 runs) -> 7-61. In one picture (5,541 quads, unconfirmed) the rounding flips fill the wedge between a
panel line and the rim line and run along the strip between the two rim lines.
- [M] So on this model the damage is made when the map is rounded to integers, not in the continuous solve and
  not by the size field. That is why `size_creases=ignore` left it at 4 of 24.
- [C, code and records] The rounding is greedy in 10 batches; its last batches fix integers that sit up to 0.9
  from their relaxed value at a period of 2, close to a coin flip.
- [I] Which integers: the ones that set the rows between two marked lines that run close together. Supported by
  the picture and by yesterday's subsets (one rim line 17 of 24, panel lines 17, any two kinds together 7-8);
  not shown directly.

`round_lookahead=0.25` (each integer fixed from farther than a quarter period is also tried at the lattice value
on the other side; the lower energy stays):

| blade, 24 runs | baseline | lookahead |
|---|---|---|
| folded faces, fallback off | 278 | 132 |
| largest rounded flip count | 2,693 | 460 |
| runs with energy ratio 2.5 or more | 9 | 4 |
| runs with 5 or more folded faces | 14 | 13 |
| all 4 lines kept, fallback on | 2 | 5 |
| all 4 lines kept, with `mark_turns=1.0` | 19 | 15 |

Whole model, all blade lines kept of 12: master 2, lookahead 2, with `mark_turns=1.0` 8 (as without lookahead).
It removes the worst rounding failures and does not change whether the lines are kept. Not a fix.

## The size fix on the public sets
The lane (`size_creases=ignore` against master, every public set, 6 replicates, with metrics) was stopped after
its first set, because that set already decides it. `cad`, 24 cases x 6 [M]:

| mesh | crease coverage | hausdorff | note |
|---|---|---|---|
| cad_box, cad_box_rot, cad_chamfer_box | unchanged | unchanged | |
| cad_cylinder | 0.86 -> 0.82 | 0.0062 -> 0.0072 | |
| cad_csg_bracket_rot | 0.31 -> 0.19 | 0.038 -> 0.074 | |
| cad_wedge | 0.96 -> 0.16 | 0.010 -> 0.036 | sharp edges dropped by the fallback in 21 of 24 runs (master 0) |

Set totals: map flips x1.6-2.6, area uncovered x13.7, hausdorff worse in every replicate on 8 of 24 cases.
- [M] `size_creases=ignore` is a trade, not a fix. On flat-faced shapes it makes the size uniform, and the small
  quads at creases were what kept the thin wedge healthy; without them its first run fails and the sharp-edge
  fallback takes the creases away.

Other variants, unmarked bands (zigzag folded faces in 36 runs / runs with a fold) and cad coverage:

| variant | bands | cad |
|---|---|---|
| master | 104 / 22 | |
| `size_creases=ignore` | 3 / 2 | wedge 0.16, bracket 0.19 |
| `size_grade=0.1` (growth of the size limited) | 12 / 7 | wedge 0.94, bracket 0.26, cylinder 0.50, chamfer box 0.21 |
| `size_grade=0.05` | 25 / 11 | cylinder 0.40, chamfer box 0.17 |
| smallest size around crease corners (single runs) | worse than master | not run |

- [M] Every variant that removes the folds on the bands costs crease coverage on some cad shape. The cause
  stands (the size step at creases); a fix that keeps #166 and costs nothing is not found yet.
- [I] The size field does two jobs at once: density by curvature, and (by accident of the crease jump) small
  quads on thin parts. A fix has to split them: curvature without the crease jump, and thin parts sized on purpose.

## What would falsify this
- A fresh worker's flip and fold counts on the same outputs differ.
- The axe's rounding flips, located on all 24 runs, do not sit between close marked lines.
- cad_wedge with `size_creases=ignore` and the sharp-edge fallback off still loses its creases.

## What I did not re-check
- The lane beyond `cad`: plates, primitives, closed, sculpts, external were not compared.
- Where the rounding flips sit: one run, one picture. Which integers are rounded from far: not instrumented.
- `round_lookahead` on anything but the axe; its cpu cost (single runs took 1.8-7.7 s; the baseline was not timed).
- No fresh worker on any table of today.
