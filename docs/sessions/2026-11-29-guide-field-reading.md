# 2026-11-29 · Claude (cloud thread) · Guide loops: a field that does not misread bends, and what the failures really are
- Repos/commits: exp/guide-ring-cycles (experiment, no PR). 3fd2851 `guide_field=smooth`. Kajetan: run the test;
  is there a way to change the reading of the field so it does not misread.
- The switch (`AUTOREMESHER_GUIDE_FIELD=smooth`, off by default): the frame field's lock, the follow step and
  the isoline constraints read the guide's direction averaged along its chain (2.5 average edges each way, hat
  weights, `smoothedGuideDirections` in featureedges) in place of each guide edge's own; a guide edge more than
  40 degrees off that direction gets no isoline. First version (lock only) changed nothing: the follow step read
  each edge against the frame and re-rounded as before.
- Prediction, written before the runs (`/tmp/why/prediction4.md`): closing rises from 68 % toward 78 to 87 %;
  refuted if it moves by less than 5 points.
- Result [M], full stack against full stack + smooth field, new shapes, knight, phenebub and head at 3k
  (678 loops, 6 runs per case, `ab.py run 3fd2851 --replicates 5`), second route within 6 loops:
  - **Refuted.** Closed 461 -> 450 of 678 (-11; by-mesh 95 % interval -47 to +21; replicates -12 +5 -3 -4 +6 -3).
  - The switch does what it was built for: follow re-rounds 2.85 -> 0.90 per run, field cones within half a
    row of the guide 3.26 -> 2.31. Isolines stay on 88 % of guide length (87 %).
  - Classes: pole on path 98 -> 96, dropped 55 -> 65, no loop in T 57 -> 50, other 7 -> 17. Staircase loops
    233 -> 213 (-50 to +3), cut rings 217 -> 228 (-7 to +31), phenebub 54 -> 63. Non-quads 5 -> 20.
  - 163 of 678 loops (24 %) change outcome between the two arms, in both directions.
  - Not run: head at 6k and 10k (228 loops).
- Fresh disprover on yesterday's trace (`/tmp/disprove8`, own parsers, no new runs), before this result was in:
  - Reproduced: bends and disagreements go together almost mechanically (a bend over 60 degrees has one in 559
    of 559); the dose table by disagreements exactly.
  - Most of the effect is between rings. Odds of failing with any disagreement: crude 6.1, within ring 2.6
    (1.5 to 4.6), within ring and target 1.5 (0.8 to 3.0). Only six or more hold within a case (3.8 and 8.9).
  - My pole trace (79 % of poles near a cone raised to one row) is close to a tautology: 59 % of the poles next
    to closing loops have the same, every cone under half a row is raised to exactly one, and 45 % of closing
    loops have a pole within half an edge of the path. Steps "forced row" and "fold" are not supported as
    mediators.
  - Its forecast for this test was 76 % (70 to 82), mine 78 to 87 %. Both too high: the result is 66 %.
  - It also found that 194 of 858 runs take their output from a later solve than the first (79 plain after a
    drop, 37 re-runs without sharp edges, 78 second draws on a perturbed input), and that `stages.jsonl`
    describes the kept solve.
- What the failures are [M, from the gate's files of the full stack arm, 151 cases = ring x target x loop]:
  - All six replicates close in 53 cases (35 %), none in 11 (7 %), **some in 87 (58 %)**. 221 of the 287
    failures (77 %) are in cases that close on another replicate, an input one float32 ulp away.
  - A ring still sets a rate: closed-of-six counts of the two arms correlate 0.74.
  - Nothing in the records tells which replicate fails (disprover: AUC 0.49 to 0.58 within ring and target).
- What that gives [M by resampling the existing replicates, 143 inputs x targets]: if the remesher tried up to
  m one-ulp replicates and kept the first whose loops all close, 1 try 72 %, 2 tries 84 %, 3 tries 88 %
  (85 % averaged over the order of replicates, 81 to 89), 6 tries 92 %. The pipeline's own ring check
  (`guide_rings`: no broken loop) agrees with the gate on 801 of 858 runs (closed by it and not by the gate: 7;
  the reverse: 50); picking with it gives 82 %, 85 % and 89 % for 2, 3 and 6 tries. Cost: a run takes 3.7 s
  (median; 90th percentile 17 s).
- Withdrawn: "the field reads the bend as a corner, and that breaks the loop" (Update 11's chain). The reading
  can be fixed and the loops break as often.
- Not done: the retry as code; a trace of where two replicates of one case part ways; head 6k/10k in this arm.
- What would falsify the new reading: a retry built into the pipeline that does not reach about 80 % with three
  tries (then its draws are not like the harness's replicates); a record found that predicts the failing
  replicate inside a case.
- What I did not re-check: the instability numbers with a fresh worker; whether the 11 never-closing cases
  share a cause; the same split on master without the stack.
