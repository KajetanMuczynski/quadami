# 2026-11-30 · Claude (cloud thread) · Folds on turning creases come from the size field; a fix that keeps #166
- Repos/commits: exp/guide-ring-cycles cff9340 (switches `size_creases=ignore`, `cone_keep`, `cone_simplify`, all off
  by default); baseline master 76a81ac. Follows `2026-11-30-turning-crease-folds-origin.md`.
- Asked (Kajetan): pinpoint the exact place, preferably without reverting #166.
- Runs: `ab.py run`, plain + 5 one-ulp replicates, 2,000 and 8,000 quads; unmarked bands `turnbands_plain`
  (36 zigzag runs), marked bands `turnbands`, private axe (`axe` blade 24 runs, `axe_whole` 12). Predictions
  were written before each test; the ones that failed are listed.

## Measured [M]
Which commit of #166: v0.2.0 43 folded faces on the zigzag bands; first commit 0c52264 (keep creases through
the remesh) 131; second 8dfba4f (drop pieces under three edges) 122; master 104.

Which stage (single runs at 8,000 quads, experiment build with `flip_dump=1`): the map's continuous solve, before
rounding, has 49 / 554 / 578 / 410 flipped triangles on band0 / 60 / 90 / 135, every one within 3 quad edges of a
turn (81-88 % within 2). Rounding and extraction inherit them.

Cones (replicates): after #166 the field has one cone per crease corner before the simplifier (band0 16, band90
55-59); the simplifier cancels pairs across the 0.45 wall (16 -> 8, 56 -> 33-36). Keeping those cones
(`cone_keep=corners`) made the folds worse with uniform size (22 -> 87), so that is not the fix.

Size field, zigzag bands, folded faces in 36 runs / runs with a fold:

| Arm | folded | runs with a fold |
|---|---|---|
| master | 104 | 22 |
| master `--adaptivity=0` (uniform size) | 22 | 1 |
| `size_creases=ignore` (default adaptivity) | 3 | 2 |

Marked bands, runs of 12 with every line kept, master -> `size_creases=ignore`: band0_both 11 -> 11; band60 top
2 -> 9, both 1 -> 6; band90 4 -> 11, 2 -> 10; band135 7 -> 9, 2 -> 7.

Axe, all 4 blade lines kept: master 2 of 24 (whole model 2 of 12); `size_creases=ignore` 4 (4);
`--adaptivity=0` 8 (5); `mark_turns=1.0` 19 (8); `size_creases=ignore` + `mark_turns=1.0` 11 (3).

## What it shows
- [M] Place: `Parameterizer::computeFaceScalingField` (`src/AutoRemesher/parameterizer.cpp`, upstream code). Its
  curvature is the angle between neighbouring vertex normals over the edge length, so the normal jump across a
  crease reads as the highest curvature: smallest size on the triangles at the crease, largest one triangle
  away. With uniform size the folds on the bands nearly vanish; with the jump across set edges left out of the
  curvature they go from 104 to 3 at the default adaptivity.
- [I] Why turns: along a straight crease the size step runs one way; where the crease turns, two steps meet at
  an angle and the continuous map flips there. Why #166: its first commit keeps creases sharp in T, which
  sharpens the step. #166 does what it was meant to; the size field was never made aware of creases (its log
  names "sizing that respects creases" as the follow-up).
- [M] The axe is a second problem. The size change that clears the bands leaves the blade at 4 of 24; uniform
  size reaches 8 of 24. `mark_turns=1.0` does more there (19 of 24) and the two do not add up.
- Predictions that failed: `--adaptivity=0` total at most 15 (22, all in one run); marked `both` bands at least
  9 of 12 (6, 10, 7); axe blade at least 15 of 24 with `size_creases=ignore` (4) and with `--adaptivity=0` (8).

## What would falsify this
- `size_creases=ignore` on the public sets (cad, plates, marked, sculpts) moves folds, coverage or quad counts
  the wrong way: then it is not a fix but a trade.
- A fresh worker's count on the same outputs differs, or the bands at other wall heights do not respond.
- On real hard-surface models with creases that turn, `size_creases=ignore` changes nothing.

## What I did not re-check
- No lane, no public set, no cpu cost, no fresh worker: `size_creases=ignore` is a candidate, not a PR.
- It changes where quads are dense on every model with creases (fewer at creases than today); not looked at.
- The switch fills crease vertices with the mean of their neighbours off the set; other choices not tried.
- Why map flips stay high in single runs with the switch (360-816) while the output has no folded face.
- Why the axe still fails: its blade is low-poly (836 triangles), so most edges bend the surface without being in
  the set [I, untested]; the earlier turn tests on it stand.
