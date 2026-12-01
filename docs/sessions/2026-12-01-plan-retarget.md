# 2026-12-01 · Claude (cloud thread) · PLAN: step 3 proper, repair the map, aim the solve at it, then round greedily
- Written and committed before any run. Third of the three tests before tracing and quantization. Step 2 (whole-
  island repair after rounding) left the blade's folds where they were: 298 to 360 against 278, 66 to 73 against 72.
- The stand-in so far was stiffening: 278 -> 181 and 72 -> 52, with the outside review's line at 50.

## The switch
`continuous_retarget=1`: after the continuous solve the untangler repairs the relaxed cover over the whole island
(patience 60, up to 300 rounds), and the cover is built once more with that map's own uv steps as the targets of
the energy. The repaired map is then the least-squares minimum, the rounding starts from it and every later solve
is pulled towards it instead of towards the frames. The rounding itself is unchanged. Off by default.

## Runs: blade, marked lines, fold fallback off, plain + 5 replicates
- S1 `continuous_retarget=1` on master's lattice (reference 278 folded faces, 83 % of line length followed).
- S2 with `cover_lattice=cones` (72, 89 %).
- S3 the cleanest input available: S2 plus `continuous_stiffen=5` and `split_bend_faces=1` (stand-in reference 52, 90 %).

## Gate
In the solve the rounding starts from, the bad faces before rounding are no more than the repair left
(`continuous_flipped + continuous_degenerate` against `retarget_bad_faces`, at most 2 apart per run): the retargeted
solve really reproduces the repaired map. If not, the switch does not do what it says and nothing is read.

## Reading (the outside review's rule, lines fixed now)
- The input was the limit: S2 or S3 at 50 folded faces or fewer with line length at 80 % or more. Then a clean map
  before rounding makes greedy rounding good enough on the blade, and tracing and quantization are not justified by
  the blade.
- The input is not the limit: S2 and S3 both at 58 or more (within 20 % of 72), S1 at 222 or more. With step 2 this
  says the whole numbers greedy rounding picks are the problem.
- Between: undecided, said as such.

## What I expect (written now)
S2 between 45 and 60. I do not know on which side of 50. The afternoon's "a cleaner map did not give a cleaner
mesh" came from arms where the repair was measured and then put back, so this is the first run in which the
rounding really starts from a repaired map.

## What would falsify a reading
- "Input was the limit": the gain coming with lost line length or non-quads (both reported).
- "Input is not the limit": the gate failing quietly (the rounding not really starting from the repaired map).
