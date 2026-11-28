# 2026-11-28 · Claude (cloud thread) · Guide loops: putting the guide's vertices back on the drawn line
- Repos/commits: exp/guide-ring-cycles (experiment, no PR). e6d9aa6 `guide_stubs_snap=1`, a0d52c0
  `guide_stubs_snap=all` and the debug line `guide line offsets`. Kajetan: do the projection first, it tests the
  one cause that was only inferred; if projected arms sit as far off, the cause is something else, keep the arm.
- Switches (both act only on an island where the stub switch collapses, that is a decimated one):
  - `guide_stubs_snap=1`: after each pass of collapses the vertex a stub's collapse left is projected onto the
    input's line (`IsotropicRemesher::snapHardStubSurvivors`).
  - `guide_stubs_snap=all`: also every vertex of a guide on a smooth surface, once, after the last pass.
- Runs: full stack + `guide_stubs=decimated` + the snap, decimated inputs (head inputs at 3k, knight, phenebub),
  342 runs and 354 loops per arm, plain + 5 one-ulp replicates. Predictions written before each arm
  (`/tmp/drop/prediction2.md`). Tables: `loop_gate.py`, `chain_offset.py`.

  | | no stub switch | stub | stub + snap | stub + snap all |
  |---|---|---|---|---|
  | closed of 354 | 70 | 209 | 212 | 211 |
  | closed at a tolerance of 0.5 edge | 58 | 178 | 186 | 198 |
  | closed at a tolerance of 0.25 edge | 39 | 88 | 98 | 141 |
  | d95 of closed loops, median, edges | 0.229 | 0.270 | 0.256 | 0.199 |
  | runs with marks dropped by the fallback, of 342 | 42 | 33 | 34 | 41 |
  | non-quad faces, total | 1 | 1 | 9 | 15 |
  | folded faces per run | 1.95 | 1.83 | 1.76 | 1.75 |

- First prediction, falsified [M]: with the survivors snapped, T's chain is as far from the drawn line as
  before (chain vertices off the line against the baseline +0.073 edge, 81 of 87 runs up; against the stub arm
  0.000, 100 up, 101 down) and the output loops are no closer (closed in both: +0.001, 85 farther, 81 closer).
  Why [M]: the survivors were on the line already. Over 494 remeshes the snap moved 31,334 of 31,415 survivors
  by a median of 0.007 of a target edge (95th percentile 0.05). "A collapsed stub's vertex is left off the
  line" was wrong.
- Second prediction, held [M, C]: with every guide vertex on the line the distance is gone. Output loops closed
  in both arms sit 0.072 edge closer than the stub arm's (132 closer, 30 farther of 162); all 6 replicates
  agree (-0.05 to -0.09), by the gate and by loopcheck's own distance. Against the baseline: -0.031 on the 52
  loops closed in both (35 closer, 17 farther). So the distance was where the guide's vertices end up after
  smoothing, splits and projection onto the surface, not the chain's chords [I: which of the three is not
  separated].
- Closing is unchanged in total by either snap (209 -> 212 and 211; by-mesh 95 % intervals -13 to +20 and
  -15 to +19), second route 211 and 211.
- Identity [M]: same switches, new commit against old (knight) 144 of 144; snap on against off on inputs that
  are not decimated (cut rings at 6k) 48 of 48 for `=1` and 48 of 48 for `=all`.
- Fresh disprover (own closure and distance code, no new runs; `/tmp/disprove6`): verdicts equal the gate's in
  1,416 of 1,416. What it changed:
  - Snap of survivors only: the unchanged total is a cancellation. Cut rings 89 -> 102, staircase loops
    109 -> 99 (difference p 0.007 by mesh; same direction in all three inputs). It changes which loops close.
  - Snap all, distance: closer than the stub arm holds with the raw drawn line, in absolute units, by mean and
    by maximum, in cut and staircase rings, in all 6 replicates. It does **not** hold on phenebub (-0.010,
    interval -0.044 to +0.006; my count from the gate's files: -0.019, 26 closer, 12 farther of 38) nor on the
    head's own three loops (6 pairs). "No farther than the baseline" holds overall but rests on 4 to 13 loops
    per replicate; in absolute units it is a tie (-0.008, interval -0.069 to +0.003).
  - Snap all, cost: on the knight at 1,400 quads the fallback drops the marks in 13 of 72 runs against the stub
    arm's 3 (the baseline has 13) [C: re-counted, same]; in the 29 runs dropped only under snap all the stub
    arm closed 17 of 31 loops. Phenebub at 3,000: 34 -> 25 closed, at 1,500: 20 -> 28 [C] (a lead, one of 7
    strata). The 15 non-quads sit in 3 staircase runs on the head, 14 of them where the extractor fell back
    ("more handles"); the stub arm has none of those fallbacks, both snap arms have. Valence-5 vertices near
    the loop 2.85 -> 3.11 per run (one of about 15 metrics).
  - No difference: folds, twisted quads, angles, irregular vertices on closed loops, boundaries.
  - Its limits: no visual check; per-stratum findings are uncorrected leads; it did not read code.
- Read: the snap of survivors is not worth keeping (no distance, a reshuffle of which loops close). Snap all
  buys distance on the head rings and the knight and costs dropped marks on the knight at 1,400; on phenebub it
  buys nothing. Kinks of T's chain rise slightly with snap all (63 runs up, 19 down against the stub arm),
  which may be why the fallback fires more.
- Not done: no change of defaults; the stub switch stays as it was; no test of the stub switch in `tests/`
  (needed before any PR); arm 1 (follow on new shapes and on undecimated inputs).
- What would falsify this: a repeat of the knight at 1,400 without the jump in dropped marks; a phenebub-like
  input with more closed pairs showing the head's gain; snap all at the last pass replaced by a snap before the
  last smoothing that keeps the distance gain without the kinks (then the cost is the order of steps, not the
  snap).
- What I did not re-check: why marks drop more on the knight at 1,400 and why phenebub gains nothing; undecimated
  targets beyond cut rings at 6k; the lane against the merge base with the new commits (switches off: the new
  code is behind the switch, identity checked on 144 runs only); ctest on a0d52c0; no mesh was looked at.
