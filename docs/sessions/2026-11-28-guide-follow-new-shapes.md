# 2026-11-28 · Claude (cloud thread) · Guide loops: does the follow step stay? New shapes and undecimated inputs
- Repos/commits: exp/guide-ring-cycles (experiment, no PR); runs at debcfe9. Kajetan: go with arm 1 (follow on
  new shapes and undecimated inputs), drop the snap of survivors, the stub arm is the baseline for a PR, snap all
  stays off and out of it.
- Arms: full stack + `guide_stubs=decimated` against the same without `guide_follow`, plain + 5 one-ulp
  replicates, `ab.py run debcfe9 --replicates 5 --no-metrics`, scored with `loop_gate.py`.
- Data:
  - A, head, not decimated: `cutrings`, `stairrings`, `realguides` at 6k and 10k (204 runs per arm). Same head
    and rings as the drop-one run, other targets; the full arm's runs are from 27 November.
  - B, new public shapes: ring pairs from `tools/bench/make_ring_pairs.py` (new; the same circle as a cut ring
    and as a staircase loop, kept by the generator's rule only): spot 3 pairs, suzanne 4 (capped, its x rings
    mirror each other), skull 4, koala 1, hand 1, demosthenes 3; two targets each (384 runs per arm). The lion
    statue gave no pair.
- Written before the runs (`/tmp/drop/prediction3.md`): the counting rule (a shape counts if T holds a guide
  chain in at least half of its reference runs), the prediction (on B's staircase loops the arm without follow
  closes fewer: by-mesh 95 % interval below 0 and at least 4 of 6 replicates negative), and the decision rule
  (follow may go only if the interval excludes a 10 % loss on staircase loops in B and in A). The file's first
  line was edited once after the launch, to correct its time; its timestamp is therefore later than the first
  runs and the order cannot be shown from the file system.
- Results, closed loops full -> without follow [M; C: loopcheck, and the disprover's own closure test equal the
  gate on 1,956 of 1,956 verdicts]:

  | loops | staircase | 95 % interval by mesh | cut | 95 % interval by mesh |
  |---|---|---|---|---|
  | B, 5 shapes that count | 124 -> 102 of 168 | -58 to +3 | 128 -> 128 of 156 | -5 to +5 |
  | A, head at 6k and 10k | 67 -> 52 of 96 | -36 to +2 | 66 -> 55 of 96 | -22 to -2 |
  | A + B | 191 -> 154 of 264 | -78 to -4 | 194 -> 183 of 252 | -25 to 0 |
  | with the drop-one inputs | 300 -> 246 of 432 | -97 to -19 | 283 -> 277 of 420 | -23 to +9 |

  A, all loops: 158 -> 130 of 228 (-51 to -8; all 6 replicates negative). No run failed.
- Reading, after the disprover (`/tmp/disprove7`, own closure code, all 1,860 runs re-measured):
  - The prediction's own test is **not met**: B's staircase interval includes 0, and so does A's. Only the pooled
    A + B excludes it, and that pooling was not written down beforehand. "Replicated" would be too strong.
  - The removal condition is clearly not met either (a 10 % staircase loss is excluded in neither set), so by
    the rule follow stays. That is "not shown removable", not "shown necessary everywhere".
  - The loss is a few rings where follow decides the outcome, and nothing elsewhere: `spstair_ym09` -16,
    `stair_yp26` -9, `sustair_ym09` -6, `stair_xp26` -5 are 36 of the 37 lost staircase loops [C: re-counted].
    11 of 21 staircase meshes are down, 4 up, 6 equal. Without the two B rings B is 96 -> 96 of 132. In those
    rings the arm without follow has the marks dropped by the fallback (spot, 6 of 6 runs) or cones on the
    guide (suzanne). Outputs of the two arms are bit-identical in 447 of 930 run pairs.
  - Spot's six replicates are nearly one solution (the same counts in every replicate), so "6 of 6 replicates"
    is one input there.
  - The cut half of the hint did not hold up: cut rings do not gain without follow (B 0, A -11). On the head
    the cut loss is two cells (`cut_zp20` and `cut_zp26` at 10k).
  - Not staircase-specific on new data: the staircase-minus-cut contrast includes 0 everywhere.
  - The loss sits in runs that are not decimated (B: 81 -> 63 not decimated, 43 -> 39 decimated).
  - Cost of follow: folded faces. A + B 2.58 against 2.44 per run without it; with demosthenes, where follow
    acts in 60 of 72 runs, 2.77 against 2.44 (interval excludes 0; demosthenes alone 4.17 against 2.42).
    Non-quads lean the other way (59 against 84, in 11 against 15 runs). Fold counts are the CLI's own.
  - Counting rule: demosthenes has the closed smooth loop in T in 35 of 72 runs, one short of half, and is left
    out. My detector (the `guide chain: loop` debug line) is narrower than the rule's words: T has guide edges
    in 72 of 72 demosthenes runs. With demosthenes in, nothing flips (staircase 129 -> 109 of 204, -57 to +6).
  - 18 closed loops in B at 1,500 quads are short (4 to 12 edges) on small rings, where a tolerance of one
    edge is loose; alike in both arms. One spot loop closes by the gate and not by loopcheck (0.86 against
    1.11); counted open, B is 118 -> 102.
- Conclusion: follow stays in the stack. It rescues a minority of rings (about 4 of 21 staircase meshes here)
  and costs some folds; which rings need it is not known.
- Not done: the core test of the stub switch and the lane against the merge base (both needed before a PR);
  no code change in this session besides the generator.
- What would falsify this: new staircase rings on new shapes where no ring is lost without follow (interval
  excluding a 10 % loss): then follow can go. A fold metric against the reference surface showing no difference
  on demosthenes: then the cost is not real.
- What I did not re-check: why those four rings need follow (no code read, no mesh looked at); targets of B
  beyond two per shape; the folds with an independent metric; the snap arms on the new shapes.
