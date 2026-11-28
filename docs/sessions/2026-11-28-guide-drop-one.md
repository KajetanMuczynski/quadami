# 2026-11-28 · Claude (cloud thread) · Guide loops: which switches of the stack carry the gain, ctest, the stub arm's distance
- Repos/commits: exp/guide-ring-cycles (experiment, no PR), debcfe9 for the runs. Kajetan's instructions: 5
  replicates per drop-one arm on the decimated inputs only; ctest before any PR; explain why the stub arm's
  loops sit farther from the line or label it unexplained.
- Drop-one arms: the full stack (`guide_follow=1 guide_separation=1 guide_rings=pad guide_keep=1
  guide_acute=keep guide_stubs=decimated`) minus one switch at a time, on head inputs at 3k (`cutrings`,
  `stairrings`, `realguides`), `knight` (750, 1400) and `phenebub` (1500, 3000): 342 runs and 354 loops per arm,
  plain + 5 one-ulp replicates, `ab.py run debcfe9 --replicates 5 --no-metrics`, scored with `loop_gate.py`.
  Closed loops of 354 [M, C: loopcheck agrees on 2,478 of 2,478 verdicts; the disprover's own test on 2,477]:

  | arm | head 3k (114) | knight (144) | phenebub (96) | all (354) | against the full stack, 95 % interval by mesh |
  |---|---|---|---|---|---|
  | full stack | 67 | 88 | 54 | 209 | |
  | no follow | 72 | 82 | 46 | 200 | -25 to +6 |
  | no keep | 57 | 75 | 47 | 179 | -39 to -21 |
  | no rings (padding) | 54 | 77 | 49 | 180 | -41 to -18 |
  | no acute | 46 | 68 | 49 | 163 | -64 to -30 |
  | no separation | 43 | 61 | 38 | 142 | -95 to -37 |
  | no stub switch (earlier run) | 36 | 20 | 14 | 70 | |

  Every one of the 6 replicates has the same sign for keep, rings, acute and separation; follow's replicates
  run from -6 to +1.
- Fresh disprover (own closure test, own statistics, no new runs; `/tmp/disprove5`):
  - Totals hold; one verdict of 2,478 differs (no separation 143 by its test).
  - Follow, my "costs nothing measurable" is weakened: the pooled 209 -> 200 is a gain on cut rings
    (89 -> 94 of 168) and on the head's own loops (11 -> 14 of 18) against a loss on staircase loops
    (109 -> 92 of 168; 5 of 6 replicates down, one equal; clustered p 0.008, about 0.08 after correcting for
    the roughly ten splits it looked at). I re-counted the split from the gate's files: same numbers [C].
    A loss of up to 25 loops is not excluded.
  - Keep, rings, acute, separation: hold in aggregate, at tolerances 0.5 and 0.25 too, and with any one mesh
    left out. Weak on phenebub alone (acute -5, interval -10 to +1). Keep and padding change few runs (288 and
    294 of 342 outputs are byte-identical to the full stack); where they act, closed loops go 31 -> 1 and
    47 -> 18.
  - "Separation carries the most" is weakened: not distinguishable from acute (difference -20, interval -50 to
    +9); at tolerance 0.25 acute costs more (-30 against -26); separation leads on staircase loops only.
  - Cost: rc 0 in all 2,394 runs. The full stack has slightly more folded faces than the arms without
    separation or acute (+0.2 per run, about 10 %). Non-quad faces in total: 1 in the full stack, 6 to 19
    without follow, acute or separation. 6 to 10 knight runs at 750 quads per arm end with genus 0 instead of
    1 (from the Euler characteristic, not inspected), the same in every arm.
  - Its limits: 3 base shapes behind 37 meshes; no fresh inputs; folds not re-implemented.
  - Error in my brief to it: `head_guides` has 3 loops, not 19 (19 is the head inputs' loops on the plain input).
- ctest [M]: 34 of 34 pass at e2a7ece (`-DAUTOREMESHER_BUILD_TESTS=ON`, all targets built). The tests run
  with the switches off; nothing in `tests/` exercises the stub switch.
- The stub arm's distance (`tools/bench/chain_offset.py`, new; single rings, same input and replicate):
  - Not a selection effect [M]: on loops that close in both arms the stub arm is farther (gate d95 +0.060 edge,
    25 up, 10 down of 35).
  - It is in T, not in the cover [M]: T's chain sits farther from the drawn line (chain vertices p95 0.122 ->
    0.199 edge, 84 of 89 runs up; drawn line off the chain 0.220 -> 0.287), while the output loop follows T's
    chain no worse (0.160 -> 0.103).
  - The band and decimation off move the chain too, less (+0.02 to +0.04), with about the same number of
    chain vertices (26, 25 against the stub's 29; baseline 39). So fewer vertices alone is not it.
  - My guess, written before the test (`/tmp/drop/prediction.md`): the chain's Taubin smoothing moves a chain
    of fewer, longer edges farther; with `guide_smooth_rounds=0` on both sides the difference of "chain
    vertices off the line" would fall under 0.025, and the guess is wrong at 0.05 or more. Result: +0.046
    (90 of 108 up); "drawn line off the chain" +0.072 against +0.082. The smoothing adds about 0.06 on both
    sides alike and is not the difference: guess mostly wrong [M].
  - What is left [I]: the collapse itself. With the smoothing off the rise goes with the number of collapses
    (Spearman 0.28, p 0.004) and the chain is shorter (length over drawn length 0.883 -> 0.833). A smooth
    chain's vertices are projected onto the surface, never back onto the drawn line, so a collapse to the
    stub's midpoint is not undone. Which step (midpoint, longer chords, no projection onto the line) is not
    isolated: **partly explained, the step is unexplained**.
- Not done: no switch removed from the stack, no new arm (no-follow on undecimated inputs, a projection of
  collapsed vertices onto the drawn line), report tables beyond Update 7.
- What would falsify this: new staircase inputs on other shapes with no loss without follow (then follow can
  go); an acute-against-separation gap whose interval excludes 0; a stub arm with collapsed vertices projected
  onto the drawn line that is still as far off (then the collapse position is not the cause).
- What I did not re-check: the drop-one arms on undecimated inputs (6k, 10k), where the switches may matter
  differently; the "no stub switch" side is the earlier commit's run (f21eaa0; the difference in `src/` is
  behind the switch, byte-identity checked on 12 runs); fold counts come from the CLI report only; no mesh was
  looked at.
